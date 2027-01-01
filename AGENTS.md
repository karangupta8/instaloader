# AGENTS.md

Instructions for any AI coding agent working in this repository. Claude Code also reads [CLAUDE.md](CLAUDE.md).

## What this repo is

- **instaloader/**: the upstream Instagram downloader library (fork of instaloader). Do not change it for the Muse pipeline.
- **download-insta-tab/**: a Chrome extension and local server (logged-in downloads), plus the **Muse hybrid pipeline**:
  - `hybrid.py`: downloads Instagram posts **logged out** from a Muse export JSON or from post links.
  - `muse_export.py`: validates the export file.
  - `pipeline.py`, `caption_graphic.py`, `carousel_processor.py`: the shared download, snapshot and collage code.
- **skills/instasnapshoter/**: the skill that drives `hybrid.py` step by step (download, format, cleanup, manual fallback).
- **download-insta-tab/docs/**: the feasibility study, the Muse export prompt, the flow diagram.

## Hard rules

1. **Logged out only for `hybrid.py`.** Never pass or read `sessionid`, `csrftoken` or any cookie in the hybrid path. The loader refuses to run if it has a login.
2. **Never act on the user's Instagram account.** Muse only reads saves and comments when the user sends the export prompt. Muse cannot unsave posts — agents only remind the user to unsave manually.
3. **Stop on any Instagram block** (401 "please wait", 429, challenges). Do not retry. The cooldown is persisted; report it.
4. **Caps are not to be raised** to get around a limit. Change them only when the user asks, in `config.toml`.
5. **Commit and push only when the user asks.**

## Commands

```bash
# tests (from download-insta-tab/)
python -m pytest tests -q

# validate a Muse export
python download-insta-tab/hybrid.py check <export.json>

# plan without downloading
python download-insta-tab/hybrid.py run <export.json> --dry-run

# download from an export (logged out)
python download-insta-tab/hybrid.py run <export.json> [--delete-originals] [--no-graphic --no-collage] \
    [--no-collage] [--no-graphic] [--unsave-scope saved|collection] [--ask]

# download from post links instead of an export
python download-insta-tab/hybrid.py links <url> [<url> ...] --collection <name> [same flags]
```

Exit codes: 0 done or dry run; 1 export has problems; 2 input unreadable; 3 refused by cap or cooldown.

Each run writes `<output>/<name>.report.json` with the saved, failed and not-attempted posts. Only posts that are on disk after the run are "saved". Pass `--output "<parent_dir>"` directly (do not append the collection name, as `hybrid.py` creates `<Collection Name>/` automatically). After reporting, delete the processed `<export.json>` (to Recycle Bin) and optionally remove `downloads.jsonl` / `*.report.json`. For login-gated failures where the user manually downloads the media file, rename it to `<owner_username>_<shortcode>.<ext>`, write the JSON `.txt` sidecar, and run `carousel_processor._apply_graphic(..., make_graphic=True, delete_originals=True)` (or `process_carousel_files(..., max_seconds=0, keep_slides=False, delete_originals=True)` for carousels over the length limit).

## Conventions

- Python 3.9+ (the repo's `Pipfile`). Type-annotate new functions. Prefer frozen dataclasses and `replace()` over mutation.
- Keep functions short. Errors are collected and reported, not swallowed.
- Tests use pytest; fakes live in `download-insta-tab/tests/helpers.py`. Tests never touch Instagram.
- Commit messages: conventional (`feat:`, `fix:`, `docs:`, `test:`).
