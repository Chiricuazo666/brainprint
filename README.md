![Brainprint — Visual memory for AI agents](docs/brainprint.svg)

**Brainprint gives your AI a project memory you can see and edit.** Save a decision once, connect it to the reason behind it, and recall the relevant summaries in a later session. You can inspect the whole graph while your agent reads just a few lines.

[Download the interactive demo](https://github.com/Chiricuazo666/brainprint/releases/download/v0.1.0/demo.html) · [Download the skill ZIP](https://github.com/Chiricuazo666/brainprint/releases/download/v0.1.0/brainprint.zip) · [Install](#install-the-skill) · [See the token counts](#what-goes-into-context)

Open the downloaded HTML file in your browser. Try searching for **offline**, following the link from **Offline maps** to **Download checks**, and saving the graph as an SVG. The demo contains 24 fictional memories and 40 connections.

## Install the skill

Brainprint runs on Python 3.9+ with the standard library. The map works offline. No API key, database or background service is required.

Ask Codex to install the [skill folder](skills/brainprint) with this prompt.

```text
Use $skill-installer to install https://github.com/Chiricuazo666/brainprint/tree/main/skills/brainprint
```

For a manual install, extract [brainprint.zip](https://github.com/Chiricuazo666/brainprint/releases/download/v0.1.0/brainprint.zip) into `.agents/skills/` in your project. You should see `.agents/skills/brainprint/SKILL.md`. See the [Codex skill guide](https://developers.openai.com/codex/skills/) for other installation locations. Agents with shell access can also use the Python commands directly.

### Give it a memory

In your project, try these prompts. Use the last one in a new chat opened in the same project.

> Use $brainprint to remember that our app queues edits offline because hikers lose service.

> Remember that every edit needs a unique ID to prevent duplicates. Link this to the offline decision and show me the brain map.

> Use $brainprint to recall what matters for sync retries in about 80 tokens.

For ongoing use, you can add this instruction to your project's `AGENTS.md`.

> Use $brainprint at the start of a task when prior decisions matter. Recall up to 120 estimated tokens. After a confirmed design change, update the relevant note with the reason and link it to related decisions. Skip secrets and personal data.

Brainprint stores what you or your agent explicitly save. It cannot see earlier chats on its own or change the model's training.

## What goes into context

Imagine adding a download button to a hiking app. The agent needs to know how tiles are packaged and when it is safe to replace a working map. Here is the complete recall output for `offline map download` on the demo vault.

```text
[offline-maps] Bundle map tiles by trail so hikers can navigate without a signal.
[download-checks] Verify each downloaded map pack before replacing the last working copy.
```

| Input from this demo | Tokens |
| --- | ---: |
| All 24 Markdown files, including details and metadata | 1,603 |
| All 24 summaries with IDs | 404 |
| Two summaries returned by recall | **35** |

Measured with `o200k_base` on the sample text alone. The counts exclude the prompt, skill instructions, tool calls and response. Total usage depends on the task, model and what the agent would otherwise read. For a small project, the skill itself can cost more than it saves.

The CLI estimates one token per four UTF-8 bytes, rounding up. `--budget 48` caps this example at 192 bytes including IDs and newlines. A model's actual token count can be higher or lower. An oversized summary is skipped in full so a condition or exception never gets cut off.

### Reproduce the demo

From a clone of this repository, run the following commands. The first creates a separate `.brainprint-demo/` vault and prints the path to its map. It refuses to overwrite an existing directory.

```sh
python3 examples/demo.py
python3 skills/brainprint/scripts/brainprint.py --vault .brainprint-demo recall "offline map download" --budget 48 --stats
```

To verify the table, install the optional `tiktoken` package in a virtual environment and run `python3 examples/demo.py --vault .brainprint-demo/measured --measure` once. The tokenizer may download its vocabulary on first use. The skill itself never needs it.

## Use the CLI

The commands below use a fresh vault in your current working directory. For a different project, use the absolute path to the script and run it from that project's root.

```sh
bp=skills/brainprint/scripts/brainprint.py

python3 "$bp" remember offline-edits "Queue edits locally when a hiker loses signal." \
  --kind decision --tag sync --source "Design review"
python3 "$bp" remember retry-ids "Give each edit a unique ID to prevent duplicate retries." \
  --kind lesson --link offline-edits --detail "Replay a saved queue twice in tests."
python3 "$bp" recall "sync" --neighbors --budget 80
python3 "$bp" show retry-ids
python3 "$bp" map
```

| Command | Behavior |
| --- | --- |
| `remember ID "summary"` | Saves a fact, decision, lesson or preference. Repeat `--tag` and `--link` as needed. |
| `recall "keywords"` | Ranks matches in IDs, titles, tags, summaries and details. Returns up to four summaries and 180 estimated tokens by default. |
| `recall "keywords" --neighbors` | Considers directly linked notes after direct matches. Use `--limit` and `--budget` to change the caps. |
| `show ID` | Reads the full Markdown for a specific note. |
| `remember ID "new summary" --replace` | Replaces the whole record. Resupply any title, kind, links, tags, source and detail you want to keep. |
| `archive ID` / `restore ID` | Moves a note out of or back into the active collection. Archived files stay on disk. |
| `map` | Builds a standalone HTML snapshot with search, filters, clickable links, zoom and SVG export. |

Search uses weighted keyword overlap and gives more weight to rarer words. It scans the active files locally, so the agent receives only the selected summaries. Try different keywords or add a tag if a synonym misses. No match produces empty standard output. Diagnostics go to standard error.

## Own your notes

- **Storage.** Each project has a `.brainprint/notes/` directory. Open it in a Markdown editor such as Obsidian. A note's filename is its ID. Use lowercase letters, numbers and hyphens, for example `offline-edits.md`.
- **Editing.** The first paragraph after the title is the summary. Put detail below it and connect notes with `[[offline-edits]]`. The CLI rereads Markdown on each query. Rebuild the map after manual edits. CLI changes refresh an existing map automatically.
- **Privacy.** The vault writes a local `.gitignore` and stores plain text. The HTML contains every active note and the SVG includes visible titles. Keep both private. Do not store credentials. Your agent may send recalled text to its model provider.
- **Scope.** Use a dedicated directory for `--vault`. Brainprint understands its own simple headers and links. It does not automatically import an existing Obsidian vault. Always verify recalled notes against the current project.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests use temporary vaults. The demo data lives in [examples/demo.py](examples/demo.py) and the packaged skill is in [skills/brainprint](skills/brainprint).
