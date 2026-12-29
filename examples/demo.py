"""Make a disposable hiking-app vault. All names, decisions and sources are fictional."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "brainprint" / "scripts"))
from brainprint import Note, Vault, recall  # noqa: E402

# A short summary is enough to recover a decision. Details stay out of recall.
ROWS = [
    ("decision", "Offline maps", "Bundle map tiles by trail so hikers can navigate without a signal.",
     "Keep each download independent. Removing one trail must leave other saved routes usable.",
     "maps offline", "tile-store pack-limits trail-preview download-checks"),
    ("decision", "Route sync", "Queue offline route edits and sync them in creation order after reconnecting.",
     "Save a client ID with each edit. Replaying the queue twice should produce the same final route.",
     "offline sync", "offline-maps edit-queue retry-policy"),
    ("decision", "Pack limits", "Ask before downloading a trail pack larger than 50 MB on cellular.",
     "Always show the final size before asking for confirmation. Wi-Fi downloads skip this step.",
     "storage mobile", "download-checks storage-meter"),
    ("decision", "Photo storage", "Store original photos on the device and sync only resized previews.",
     "A user can request the original from the device that captured it. Keep its orientation metadata.",
     "media storage", "photo-size image-cache"),
    ("decision", "Privacy defaults", "Keep new tracks private until the hiker chooses to share a link.",
     "The share action must display the route and the endpoints that will be visible.",
     "sharing privacy", "hidden-endpoints location-access"),
    ("decision", "Retry policy", "Retry transient failures three times with increasing delays.",
     "Stop immediately on invalid input. Preserve the unsent change for manual correction.",
     "sync network", "edit-queue"),
    ("lesson", "Download checks", "Verify each downloaded map pack before replacing the last working copy.",
     "A lost connection during a large transfer left an empty map. Stage and validate the replacement first.",
     "maps reliability", "tile-store stale-tiles storage-meter"),
    ("lesson", "Stale tiles", "Cache keys need the trail version as well as its ID.",
     "Two revisions once shared the same cache key. A reopened route showed an obsolete footbridge.",
     "maps cache", "tile-store"),
    ("lesson", "Duplicate edits", "Deduplicate by edit ID because reconnect events can arrive twice.",
     "Exercise this case by toggling airplane mode quickly after saving a change.",
     "sync tests", "edit-queue retry-policy"),
    ("lesson", "Hidden endpoints", "Strip the first and last 200 metres from public tracks by default.",
     "A marker hidden in the UI can still leak through the exported geometry. Trim the data before export.",
     "sharing privacy", "export-format"),
    ("lesson", "Battery drain", "Pause high precision GPS updates while route recording is paused.",
     "A paused recording used the same power as an active hike during the field trial.",
     "gps mobile", "location-access elevation-chart"),
    ("lesson", "Image cache", "Cap decoded previews so scrolling through a long trip stays responsive.",
     "Measure memory while opening the album twice. The second pass should reuse recent thumbnails.",
     "media mobile", "photo-size"),
    ("fact", "Tile store", "The local map index tracks the version and size of every saved tile pack.",
     "Look up a pack by trail ID. Read the index before calculating space needed for an update.",
     "maps storage", "storage-meter elevation-data"),
    ("fact", "Edit queue", "Pending route changes live in a SQLite table with a unique edit ID.",
     "The queue and the local route are updated in the same transaction.",
     "sync storage", "tile-store"),
    ("fact", "Photo size", "Preview images have a maximum long edge of 1,280 pixels.",
     "The photo picker can return a portrait or landscape file. Preserve its original aspect ratio.",
     "media dimensions", "trail-preview"),
    ("fact", "Location access", "The app requests location permission when a hiker starts recording.",
     "Browsing saved trails must work if permission is declined. Show the trailhead instead of the current position.",
     "gps privacy", "trail-preview"),
    ("fact", "Export format", "Track downloads use GPX with timestamps in UTC.",
     "The file includes elevation in metres. Import tests cover routes recorded across time zones.",
     "sharing data", "elevation-data"),
    ("fact", "Elevation data", "Elevation samples are spaced at 25 metre intervals along each trail.",
     "A route shorter than the interval still has samples at both endpoints.",
     "terrain data", "elevation-chart"),
    ("preference", "Trail preview", "Show distance and elevation gain before the route description.",
     "Hikers compare these figures first. The opening screen should leave space for a trail photo.",
     "design routes", "elevation-chart distance-units trail-colors"),
    ("preference", "Storage meter", "Show free space alongside the size of a planned download.",
     "Use the same units for each figure to make the comparison quick.",
     "design storage", "trail-preview"),
    ("preference", "Trail colors", "Pair each difficulty color with a distinct shape and a text label.",
     "The legend must remain readable in bright light and in grayscale printouts.",
     "accessibility design", "elevation-chart"),
    ("preference", "Distance units", "Use kilometres by default and remember a manual switch to miles.",
     "The setting applies to trail previews and recorded hikes. Keep underlying measurements in metres.",
     "units settings", "elevation-chart"),
    ("preference", "Elevation chart", "Mark the steepest climb directly on the elevation profile.",
     "Keep the label visible without hovering. A tap reveals distance from the start.",
     "terrain design", "large-controls"),
    ("preference", "Large controls", "Keep the pause button large enough to use with gloves.",
     "Use the same hit area for resume. Put the end recording action away from both controls.",
     "accessibility mobile", "battery-drain trail-preview"),
]


def seed(vault):
    if vault.base.exists():
        raise ValueError("Choose a new demo directory to avoid mixing sample and real notes.")
    for index, (kind, title, summary, detail, tags, links) in enumerate(ROWS, 1):
        source = {"decision": "Design log", "fact": "Technical notes",
                  "lesson": "Field test", "preference": "User research"}[kind]
        note = Note(title.lower().replace(" ", "-"), title, kind, summary, detail,
                    tags.split(), links.split(), f"{source} · {index:02d}")
        vault.remember(note)
    vault.draw()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path(".brainprint-demo"))
    parser.add_argument("--measure", action="store_true", help="use optional tiktoken on the sample only")
    args = parser.parse_args()
    directory = Vault(args.vault)
    try:
        seed(directory)
    except ValueError as error:
        parser.error(str(error))
    print(directory.snapshot.absolute())
    notes = directory.read()
    result, _ = recall(notes, "offline map download", 48, 4)
    print(result, end="")
    if args.measure:
        import tiktoken
        encoding = tiktoken.get_encoding("o200k_base")
        full = "".join(directory.path(key).read_text(encoding="utf-8") for key in notes)
        summaries = "".join(note.line for note in notes.values())
        for name, text in (("All Markdown", full), ("All summaries", summaries), ("Recall", result)):
            print(f"{name} · {len(encoding.encode(text))} tokens")
