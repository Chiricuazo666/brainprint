#!/usr/bin/env python3
"""Brainprint. Local Markdown memories, ranked recall and a portable brain map."""
import argparse
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
KINDS = ("decision", "fact", "lesson", "preference")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
WIKI = re.compile(r"\[\[([a-z0-9-]+)(?:\|[^\]\n]*)?\]\]")
STOP = set("a about an and are as at be by did do does for from how i in is it of on or our that the this to was we what when where why with".split())


def slug(value):
    if not SLUG.fullmatch(value) or len(value) > 80:
        raise ValueError("Use a short lowercase ID with letters, digits and hyphens.")
    return value


def compact(value):
    return " ".join(value.split())


def terms(value):
    words = set(re.findall(r"[^\W_]+", value.casefold())) - STOP
    # Align simple plurals such as map/maps without requiring a stemmer.
    return {w[:-1] if w.isascii() and len(w) > 3 and w.endswith("s")
            and not w.endswith(("ss", "us", "is")) else w for w in words}


def estimate(text):
    """A simple, reproducible heuristic. Includes all output formatting."""
    return (len(text.encode("utf-8")) + 3) // 4


@dataclass
class Note:
    id: str
    title: str
    kind: str
    summary: str
    detail: str
    tags: list
    links: list
    source: str

    @property
    def line(self):
        return f"[{self.id}] {self.summary}\n"

    def markdown(self):
        fields = {"kind": self.kind, "tags": self.tags, "source": self.source}
        header = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
        parts = ["---\n" + header + "\n---", "# " + self.title, self.summary]
        if self.detail:
            parts.append(self.detail)
        if self.links:
            parts.append("Linked: " + " ".join(f"[[{key}]]" for key in self.links))
        return "\n\n".join(parts) + "\n"


def parse_note(key, raw):
    """Read our small front matter subset and ordinary Markdown without a header."""
    meta = {}
    if raw.startswith("---\n"):
        header, end, raw = raw[4:].partition("\n---\n")
        if not end:
            raise ValueError(f"{key}: missing closing ---")
        for line in header.splitlines():
            field, sep, value = line.partition(":")
            if sep and field in ("kind", "tags", "source"):
                value = value.strip()
                try:
                    meta[field] = json.loads(value)
                except json.JSONDecodeError:
                    meta[field] = value.strip("'")
    raw = raw.strip()
    links = sorted(set(WIKI.findall(raw)) - {key})
    raw = re.sub(r"(?m)^Linked: (?:\[\[[a-z0-9-]+\]\][ \t]*)+$", "", raw).strip()
    title = key.replace("-", " ").capitalize()
    if raw.startswith("# "):
        heading, _, raw = raw.partition("\n")
        title = heading[2:].strip() or title
    summary, *rest = re.split(r"\n[ \t]*\n", raw.strip(), maxsplit=1)
    kind = meta.get("kind", "fact")
    tags = meta.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.strip("[]").split(",") if t.strip()]
    if kind not in KINDS or not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError(f"{key}: invalid kind or tags")
    if not summary:
        raise ValueError(f"{key}: include a summary paragraph")
    return Note(key, title, kind, compact(summary), rest[0].strip() if rest else "",
                tags, links, str(meta.get("source", "")))


def graph(notes):
    adjacent = {key: set() for key in notes}
    for note in notes.values():
        for target in note.links:
            if target in notes and target != note.id:
                adjacent[note.id].add(target)
                adjacent[target].add(note.id)
    return adjacent


def rank(notes, query, neighbors=False):
    """Weight rare terms and structured fields, then optionally follow one hop."""
    wanted = terms(query)
    scores, frequency = {}, Counter()
    weights = {}
    for key, note in notes.items():
        matches = Counter()
        for text, weight in ((key, 7), (note.title, 5), (" ".join(note.tags), 4),
                             (note.summary, 3), (note.detail, 1)):
            for word in wanted & terms(text):
                matches[word] += weight
        if matches:
            weights[key] = matches
            frequency.update(matches.keys())
    for key, matches in weights.items():
        scores[key] = sum(w * (1 + math.log((len(notes) + 1) / (frequency[t] + 1)))
                          for t, w in sorted(matches.items())) * len(matches)
    if neighbors:
        edges = graph(notes)
        for key, score in list(scores.items()):
            for related in edges[key]:
                if related not in weights:
                    scores[related] = max(scores.get(related, 0), score * 0.15)
    return sorted(scores, key=lambda key: (key not in weights, -scores[key], key))


def recall(notes, query, budget, limit, neighbors=False):
    lines = []
    ordered = rank(notes, query, neighbors)
    for key in ordered:
        line = notes[key].line
        if estimate("".join(lines) + line) <= budget:
            lines.append(line)
        if len(lines) == limit:
            break
    return "".join(lines), len(ordered)


def render(notes):
    # JSON is inert data. A literal '<' could close the script element.
    payload = [dict(asdict(n), tokens=estimate(n.line)) for n in notes.values()]
    data = json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c")
    template = (ASSETS / "map.html").read_text(encoding="utf-8")
    art = (ASSETS / "brain.svg").read_text(encoding="utf-8")
    return template.replace("<!--BRAIN-->", art).replace("/*NOTES*/", data)


def save(path, content, replace=False):
    """Publish a complete file. An exclusive link prevents accidental overwrites."""
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     delete=False, newline="\n") as handle:
        tmp = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            if replace:
                os.replace(tmp, path)
            else:
                os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


class Vault:
    def __init__(self, base):
        self.base = base
        self.active = base / "notes"
        self.archive = base / "archive"
        self.snapshot = base / "map.html"
        for path in (base, self.active, self.archive, self.snapshot, base / ".gitignore"):
            if path.is_symlink():
                raise ValueError(f"Refusing a symlink at {path}")

    def prepare(self):
        # A mistaken --vault . must never hide or overwrite project files.
        ignore = self.base / ".gitignore"
        if self.base.is_dir() and any(self.base.iterdir()):
            if not ignore.is_file() or ignore.read_text(encoding="utf-8").strip() != "*":
                raise ValueError("Choose an empty directory or an existing Brainprint vault.")
        self.base.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not ignore.exists():
            save(ignore, "*\n")
        self.active.mkdir(exist_ok=True, mode=0o700)

    def path(self, key, archived=False):
        path = (self.archive if archived else self.active) / (slug(key) + ".md")
        if path.is_symlink():
            raise ValueError(f"Refusing a symlink at {path}")
        return path

    def read(self):
        notes = {}
        for path in sorted(self.active.glob("*.md")):
            if path.is_symlink() or not path.is_file():
                continue
            key = slug(path.stem)
            notes[key] = parse_note(key, path.read_text(encoding="utf-8"))
        return notes

    def remember(self, note, replace=False):
        self.prepare()
        path = self.path(note.id)
        if self.path(note.id, True).exists():
            raise ValueError(f"{note.id} is archived. Restore it first.")
        if path.exists() and not replace:
            raise ValueError(f"{note.id} already exists. Inspect with show before using --replace.")
        save(path, note.markdown(), replace)

    def move(self, key, restore):
        src, dest = self.path(key, restore), self.path(key, not restore)
        if not src.is_file() or dest.exists():
            raise ValueError("Check the source ID and whether the destination already exists.")
        self.prepare()
        dest.parent.mkdir(exist_ok=True, mode=0o700)
        os.link(src, dest)
        src.unlink()

    def draw(self):
        self.prepare()
        save(self.snapshot, render(self.read()), replace=True)


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Use a positive integer.")
    return number


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--vault", type=Path, default=Path(".brainprint"), help="memory directory")
    sub = cli.add_subparsers(required=True, dest="action")
    add = sub.add_parser("remember", help="save a short, durable memory")
    add.add_argument("id", type=slug)
    add.add_argument("summary")
    add.add_argument("--title")
    add.add_argument("--kind", choices=KINDS, default="fact")
    add.add_argument("--tag", default=[], action="append", help="repeat for more tags")
    add.add_argument("--link", default=[], action="append", type=slug, help="related ID, repeatable")
    add.add_argument("--detail", default="")
    add.add_argument("--source", default="")
    add.add_argument("--replace", action="store_true", help="replace the entire record")
    query = sub.add_parser("recall", help="return relevant summaries under an estimated token budget")
    query.add_argument("query")
    query.add_argument("--limit", default=4, type=positive)
    query.add_argument("--budget", default=180, type=positive, help="estimated tokens, 4 UTF-8 bytes each")
    query.add_argument("--stats", action="store_true", help="show diagnostics on stderr")
    query.add_argument("--neighbors", action="store_true", help="also consider directly linked notes")
    for cmd, help_text in (("show", "read one full note"), ("archive", "exclude a note from recall"),
                           ("restore", "reactivate an archived note")):
        sub.add_parser(cmd, help=help_text).add_argument("id", type=slug)
    sub.add_parser("map", help="write a searchable, offline HTML snapshot")
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        vault = Vault(args.vault)
        if args.action == "recall":
            notes = vault.read()
            result, found = recall(notes, args.query, args.budget, args.limit, args.neighbors)
            sys.stdout.write(result)
            if not result:
                print("No complete match fits the budget." if found else "No matching memories.", file=sys.stderr)
            if args.stats:
                print(f"{len(notes)} active · {found} candidates · {len(result.splitlines())} returned · "
                      f"~{estimate(result)}/{args.budget} tokens", file=sys.stderr)
            return
        if args.action == "show":
            sys.stdout.write(vault.path(args.id).read_text(encoding="utf-8"))
            return
        if args.action == "map":
            vault.draw()
            print(vault.snapshot.absolute())
            return
        if args.action == "remember":
            summary = compact(args.summary)
            if not summary or len(summary) > 500:
                raise ValueError("Use a 1–500 character summary. Put longer context in --detail.")
            title = compact(args.title or "") or args.id.replace("-", " ").capitalize()
            note = Note(args.id, title, args.kind, summary, args.detail.strip(),
                        sorted(set(args.tag)), sorted(set(args.link) - {args.id}), args.source)
            vault.remember(note, args.replace)
            print(f"Saved {args.id}")
        else:
            vault.move(args.id, args.action == "restore")
            print(f"{args.action.capitalize()}d {args.id}")
        if vault.snapshot.exists():
            try:
                vault.draw()
            except (OSError, ValueError) as error:
                # Do not leave a stale view of an archived or corrected note.
                vault.snapshot.unlink(missing_ok=True)
                print(f"Change saved, but map needs a rebuild: {error}", file=sys.stderr)
    except (OSError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
