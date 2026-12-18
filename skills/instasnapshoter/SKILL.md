---
name: instasnapshoter
description: Archive Instagram saved posts, logged out. Reads a Muse export JSON or a list of post links, downloads the posts, builds caption snapshots, carousel collages and sequence videos, and produces the unsave prompt to paste back into Muse. Use when the user has a Muse export, gives Instagram post links to save, asks to run the Muse pipeline or export, asks to format or snapshot saved posts, or asks to unsave them.
---

# Muse hybrid pipeline

`download-insta-tab/hybrid.py` downloads Instagram posts **logged out**: no session cookie is read, passed or sent. It takes one of two inputs:

- a **Muse export** (JSON): the post list, in save order, with top comments written by Muse. Captions and media come from Instagram, comments from the file.
- **post links**: no comments (they need a login), so the `.txt` has an empty comment list.

Paths are relative to the repo root `d:\ProjStuff\instaloader`. See also [AGENTS.md](../../AGENTS.md).

## Never

- Never pass `--sessionid` or `--csrftoken`, or read cookies from anywhere. `hybrid.py` has no login path and refuses a loader that has one.
- Never run the Muse steps yourself. The user sends the export prompt and pastes the unsave prompt into Muse.
- Never unsave anything directly. The output is a prompt for the user to paste.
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
   - the unsave prompt, in a code block, to paste into Muse.

6. **Next batch.** Suggest the next export prompt, with `SKIP` set to the failed shortcodes and the next range. Ordering is oldest save first.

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
