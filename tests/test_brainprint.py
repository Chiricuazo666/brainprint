"""Behavior checks. All writes use temporary vaults."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "brainprint" / "scripts" / "brainprint.py"
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(ROOT / "examples"))
import brainprint as bp
import demo


class MemoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault = bp.Vault(self.root / "memory")

    def cli(self, *args, error=False):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if error:
                with self.assertRaises(SystemExit) as failure:
                    bp.main(["--vault", str(self.vault.base), *args])
                self.assertEqual(failure.exception.code, 2)
            else:
                bp.main(["--vault", str(self.vault.base), *args])
        return out.getvalue(), err.getvalue()

    def test_miss_has_no_side_effects(self):
        out, err = self.cli("recall", "irrelevant")
        self.assertEqual("", out)
        self.assertIn("No matching", err)
        self.assertFalse(self.vault.base.exists())

    def test_new_session_and_project_isolation(self):
        def run(cwd, *args):
            return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd,
                                  capture_output=True, text=True, check=True).stdout
        run(self.root, "remember", "units", "Prefer metres for distances.")
        self.assertIn("metres", run(self.root, "recall", "units"))
        other = self.root / "other"
        other.mkdir()
        self.assertEqual("", run(other, "recall", "units"))
        self.assertEqual("*", (self.root / ".brainprint" / ".gitignore").read_text().strip())

    def test_markdown_roundtrip_and_edit(self):
        self.cli("remember", "map-store", "Keep every tile.", "--kind", "decision",
                 "--title", "Map storage", "--tag", "terrain", "--link", "sync",
                 "--source", 'Log "B" · 2', "--detail", "More\n\nParagraphs")
        note = self.vault.read()["map-store"]
        self.assertEqual(note.source, 'Log "B" · 2')
        self.assertEqual(note.detail, "More\n\nParagraphs")
        self.assertEqual(note.tags, ["terrain"])
        self.assertEqual(note.links, ["sync"])
        path = self.vault.path("map-store")
        path.write_text(path.read_text(encoding="utf-8").replace("every", "one"), encoding="utf-8")
        self.assertEqual("[map-store] Keep one tile.\n", self.cli("recall", "terrain")[0])
        self.assertIn("Paragraphs", self.cli("show", "map-store")[0])

    def test_refuse_duplicate_and_allow_explicit_revision(self):
        self.cli("remember", "revision", "Keep the blue theme.")
        self.cli("remember", "revision", "Use green.", error=True)
        self.assertIn("blue", self.cli("show", "revision")[0])
        self.cli("remember", "revision", "Use green.", "--replace")
        self.assertNotIn("blue", self.cli("show", "revision")[0])
        self.assertIn("green", self.cli("recall", "revision")[0])

    def test_rank_limit_and_unrelated_results(self):
        self.cli("remember", "general", "There is a map.")
        self.cli("remember", "offline-maps", "Show downloaded trails.")
        self.cli("remember", "other", "Music is loud.")
        out, err = self.cli("recall", "offline map", "--limit", "1", "--stats")
        self.assertEqual("[offline-maps] Show downloaded trails.\n", out)
        self.assertIn("2 candidates", err)
        self.assertNotIn("other", self.cli("recall", "maps")[0])
        self.assertEqual("", self.cli("recall", "what is the")[0])

    def test_only_whole_summaries_fit_even_with_multibyte_text(self):
        self.cli("remember", "color", "🧠"*50+" Avoid red unless confirmed.")
        self.cli("remember", "x", "Color café.")
        line = "[x] Color café.\n"
        budget = (len(line.encode())+3)//4
        self.assertEqual(line, self.cli("recall", "color", "--budget", str(budget))[0])
        out, err = self.cli("recall", "color", "--budget", str(budget-1))
        self.assertEqual("", out)
        self.assertIn("budget", err)
        for size in range(1, 95):
            out, _ = self.cli("recall", "color", "--budget", str(size))
            self.assertLessEqual(len(out.encode()), size*4)
            if "🧠" in out:
                self.assertIn("unless confirmed.", out)

    def test_neighbors_follow_links_in_both_directions_once(self):
        self.cli("remember", "a", "Apple.", "--link", "b", "--link", "missing")
        self.cli("remember", "b", "Pear.", "--link", "c")
        self.cli("remember", "c", "Lemon.")
        self.assertEqual("[a] Apple.\n", self.cli("recall", "apple")[0])
        self.assertEqual("[a] Apple.\n[b] Pear.\n", self.cli("recall", "apple", "--neighbors")[0])
        self.assertIn("[a]", self.cli("recall", "pear", "--neighbors")[0])

    def test_archive_restore_refresh_existing_map(self):
        self.cli("map")
        self.cli("remember", "orchard", "Pomegranate.")
        self.assertIn("Pomegranate", self.vault.snapshot.read_text(encoding="utf-8"))
        self.cli("archive", "orchard")
        self.assertEqual("", self.cli("recall", "orchard")[0])
        self.assertNotIn("Pomegranate", self.vault.snapshot.read_text(encoding="utf-8"))
        self.cli("remember", "orchard", "Replacement", error=True)
        self.cli("restore", "orchard")
        self.assertIn("Pomegranate", self.cli("recall", "orchard")[0])

    def test_bad_input_and_traversal(self):
        for key in ("../other", "x.md", "x/y", "._", "a"*81):
            self.cli("remember", key, "Unsafe filename", error=True)
        self.cli("remember", "empty", "  ", error=True)
        self.cli("recall", "foo", "--budget", "0", error=True)
        self.assertFalse((self.root / "other.md").exists())

    def test_never_follow_symlinks(self):
        target = self.root / "elsewhere"
        target.write_text("Outside")
        self.vault.prepare()
        try:
            self.vault.path("link").symlink_to(target)
        except OSError:
            self.skipTest("Symlinks unavailable")
        self.cli("show", "link", error=True)
        self.cli("remember", "link", "Modified", "--replace", error=True)
        self.assertEqual("", self.cli("recall", "outside")[0])
        self.assertEqual(target.read_text(), "Outside")

    def test_refuse_to_take_over_a_non_vault(self):
        self.vault.base.mkdir()
        self.vault.snapshot.write_text("Original")
        self.cli("map", error=True)
        self.assertEqual("Original", self.vault.snapshot.read_text())
        self.assertFalse((self.vault.base / ".gitignore").exists())

    def test_html_treats_note_as_inert_text(self):
        untrusted = '</script><img src=x onerror="alert(1)">'
        self.cli("remember", "example", untrusted, "--source", untrusted)
        self.cli("map")
        page = self.vault.snapshot.read_text(encoding="utf-8")
        self.assertNotIn(untrusted, page)
        data = json.loads(re.search(r'id="data">(.*?)</script>', page).group(1))
        self.assertEqual(data[0]["summary"], untrusted)
        self.assertNotIn("innerHTML", page)

    def test_demo_and_reproducible_query(self):
        demo.seed(self.vault)
        notes = self.vault.read()
        self.assertEqual(len(notes), 24)
        self.assertEqual(sum(map(len, bp.graph(notes).values()))//2, 40)
        for n in notes.values():
            self.assertLessEqual(set(n.links), set(notes))
        out, _ = self.cli("recall", "offline map download", "--budget", "48")
        self.assertEqual(out, notes["offline-maps"].line + notes["download-checks"].line)
        with self.assertRaises(ValueError):
            demo.seed(self.vault)


if __name__ == "__main__":
    unittest.main()
