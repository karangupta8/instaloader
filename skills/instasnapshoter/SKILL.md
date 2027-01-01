---
name: instasnapshoter
description: Archive Instagram saved posts, logged out. Reads a Muse export JSON or a list of post links, downloads the posts, builds caption snapshots, carousel collages and sequence videos, and reminds the user to unsave the saved posts manually. Use when the user has a Muse export, gives Instagram post links to save, asks to run the Muse pipeline or export, or asks to format or snapshot saved posts.
---

# Instasnapshoter

Archive Instagram saved posts: download them logged out, format them, then remind the user to unsave them manually.

## Inputs: take what the user gives

Accept any mix. Decide, then run. Ask only for something that is missing.

| The user gives | Do |
|---|---|
| A Muse export JSON (a path, or a file in Downloads or Drive) | Check, dry run, ask options, run |
| Instagram post, reel or tv links | `links` with a collection name (ask, or use "Links"), ask options, run |
| An export and links | Run the export, then the links as a second run with its own collection name |
| Options in words ("keep originals", "raw only", "unsave from the collection") | Map them to flags and ask only the questions still open |
| "Just check it" | Check only |
| Nothing usable | Ask for the file or the links |

Only post, reel and tv links work. Any other link (a profile, a hashtag) makes `links` exit 2; say so and ask for post links.


`download-insta-tab/hybrid.py` downloads Instagram posts **logged out**: no session cookie is read, passed or sent. It takes one of two inputs:

- a **Muse export** (JSON): the post list, in save order, with top comments written by Muse. Captions and media come from Instagram, comments from the file.
- **post links**: no comments (they need a login), so the `.txt` has an empty comment list.

Run every command from the repo root (the folder that holds `download-insta-tab/` and `skills/`). All paths below are relative to it. See also [AGENTS.md](../../AGENTS.md).

## Never

- Never pass `--sessionid` or `--csrftoken`, or read cookies from anywhere. `hybrid.py` has no login path and refuses a loader that has one.
- Never run the Muse steps yourself. The user sends the export prompt to Muse.
- Never unsave anything directly. Muse cannot unsave posts — just remind the user to unsave the saved posts manually.
- Never retry after an Instagram block (401 or 429). The run stops and starts a cooldown. Report it and stop.

## Steps

1. **Check the input.**
   - Muse file: `python download-insta-tab/hybrid.py check <export.json>`
     - Exit 2: not readable as an export. Show the message.
     - Exit 1: problems are listed. Show them and say the user should ask Muse to fix exactly these and re-send. Stop.
     - Exit 0: continue. Show warnings (possible truncation, lost characters); they are not blockers, but mention them.
   - Links: no check needed. `links` validates each link itself.

2. **Dry run.** Run the same command with `--dry-run` and show the plan: folder, post count, options.

3. **Ask the options** with AskUserQuestion, unless the user already said them. Questions, in order:
   - Delete the original files after building the snapshot (keep only the snapshot)? Default no.
   - Save raw media and `.txt` only, with no caption graphic or collage? Default no. If yes, skip the next two.
   - Build the caption graphic? Default yes.
   - Build the carousel collage? Default yes.
   - Unsave the posts from everywhere after download (Saved and all collections)? Default yes.

   Map the answers to flags: `--delete-originals`, `--no-graphic --no-collage`, `--no-graphic`, `--no-collage`, `--unsave-scope saved|collection`. Then run without `--ask`, since the answers are already known. Use `--ask` only when the user wants to answer at the terminal.

4. **Run.** `python download-insta-tab/hybrid.py run <export.json> <flags>` or `python download-insta-tab/hybrid.py links <url> [<url> ...] --collection <name> <flags>`. Pacing is built in (6–15 s between posts), so it can take minutes.

5. **Report.** Read `<output>/<name>.report.json` (`<name>` is the export file's name, or `<collection>-links` for links). Output is `config.toml`'s `output`, or `--output`. Give the user:
   - counts: saved, failed, not attempted, unavailable;
   - each failed post and its reason;
   - whether the run stopped early (block or cooldown), and when the next run can start;
   - a short reminder for the user to unsave the saved posts manually (do not generate a Muse unsave prompt, since Muse cannot unsave).

6. **Delete the processed export JSON.** Once the run and report are complete (no unresolved check errors), delete the processed `<export.json>` file (send it to the Recycle Bin so it can still be recovered if needed) to avoid clutter, accumulation, or confusion on future runs. Optionally remove `downloads.jsonl` and `*.report.json` from the output folders if the user wants clean media-only folders.

7. **Manual download fallback.** When a post fails because it needs a login (private or age-gated) and the user manually downloads the media file and says to process it:
   - Rename and move the file into `<output>/<Collection Name>/<owner_username>_<shortcode>.<ext>`.
   - Write `<owner_username>_<shortcode>.txt` as JSON containing `shortcode`, `owner_username`, `url`, `caption`, and `comments` / `top_comments` from the export JSON.
   - Run `carousel_processor._apply_graphic(path, make_graphic=True, delete_originals=True)` (or `process_carousel_files(..., max_seconds=0, keep_slides=False, delete_originals=True)` for carousels over the length limit) so only the final `*_snapshot.<ext>` (or `*_carousel_snapshot.<ext>`) remains.
   - Remind the user to unsave the processed post manually.

8. **Next batch.** Suggest the next export prompt, with `SKIP` set to the failed shortcodes and the next range. Ordering is oldest save first. Use `--output "<parent_dir>"` directly (do not append the collection name to `--output`, as `hybrid.py` creates the `<Collection Name>` subfolder automatically). When writing a Muse export prompt, use the exact `muse-export/1` keys: `owner_username`, `top_comments`, and comment `username`.

## Flags

`--dry-run`, `--ask`, `--delete-originals`, `--no-collage`, `--no-graphic`, `--unsave-scope saved|collection`, `--output DIR`, and for `links` also `--collection NAME`.

Caps, pacing and cooldown come from `config.toml` (`max_batch`, `daily_cap`, `cooldown_minutes`, `post_delay`). Do not change them to get around a cap.

## Exit codes

- 0: done, or a dry run.
- 1: the export has problems (nothing downloaded).
- 2: the input can't be read (bad file, or a link that isn't an Instagram post).
- 3: refused by a cap or cooldown (nothing downloaded).

## Checking captions

`hybrid.py check <file> --verify-captions 5` fetches the first five captions logged out and reports exact matches. It makes network calls, so run it only when the user asks.
