# ClipMind

ClipMind watches Obsidian text notes for Xiaohongshu and Douyin links, downloads the media, and adds WhisperX transcripts back into the note as Obsidian embeds.

## Layout

```text
src/clipmind/              App code, media sync, transcription, GUI
vendor/xhs-downloader/     Vendored Xiaohongshu downloader source
vendor/douk-downloader/    Vendored Douyin downloader source
config/                    Copied downloader settings
scripts/                   Local setup helpers
```

The vendored downloader source intentionally excludes virtual environments, caches, downloaded media, and database files.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
scripts/setup_downloaders.sh
pnpm install
```

Then launch the Tauri development app:

```bash
pnpm tauri dev
```

The Tauri shell runs the Vite/TypeScript UI and starts the Python workflow
through the local `.venv/bin/python` interpreter. Python task output is emitted
as JSON Lines and streamed back into the desktop UI as logs and progress events.

Use the Downloader Cookies panel in the Tauri UI to paste your own Xiaohongshu
and Douyin browser cookies. The app stores them in the downloader settings files
that the vendored tools already read, so users do not need to hand-edit JSON
configuration files.

Legacy pywebview GUI fallback:

```bash
.venv/bin/clipmind-gui
```

The pywebview entry point is kept during the first Tauri migration stage so the
old UI remains available while the Tauri shell stabilizes.

## Developer Commands

```bash
# Run the structured Python workflow CLI directly
PYTHONPATH=src .venv/bin/python -m clipmind.cli run download --path /path/to/notes
PYTHONPATH=src .venv/bin/python -m clipmind.cli run transcribe --path /path/to/notes
PYTHONPATH=src .venv/bin/python -m clipmind.cli run all --path /path/to/notes --force

# Check the frontend and Rust shell
pnpm run build
cd src-tauri && cargo check
```

## Supported Note Files

ClipMind scans `.md` and `.txt` files in the selected directory. Transcript files are still written as `.md` so they can be embedded in Obsidian.
