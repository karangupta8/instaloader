# Prompt for an agent

Paste this into Claude Code (or another agent) opened in `d:\ProjStuff\instaloader`. Add what you have underneath: a Muse export file, one or more Instagram links, or nothing. The agent works out the rest.

---

```
You are working in the repo at d:\ProjStuff\instaloader. Read AGENTS.md first, then use the
instasnapshoter skill (skills/instasnapshoter/SKILL.md) to download my Instagram posts.

Rules:
- Download logged out only. Never pass or read a session cookie. hybrid.py refuses a loader with a login.
- Never touch my Instagram account. Only produce the unsave prompt for me to paste into Muse.
- If Instagram returns 401 "please wait" or 429, stop and report. Do not retry.
- Do not raise the caps in config.toml.
- Do not commit or push unless I ask.

Work out the input from what I give you:
1. A Muse export file (.json, any path, or a Drive/Downloads path): run `hybrid.py check`, then the
   dry run, then the real run. If check reports errors, show them and stop.
2. Instagram post, reel or tv links (instagram.com/p/…, /reel/…, /tv/…): run `hybrid.py links`
   with --collection set to a name I give, or "Links" if I don't.
3. Flags or options I mention in words: map them to flags (see the skill's table). If I don't
   mention options, ask me the five questions in the skill, one at a time, before the real run.
4. Nothing but a request to "run the Muse pipeline": ask me for the export file or the links.

Each time, report: counts saved / failed / not attempted / unavailable; each failed post and why;
whether the run stopped early and when it can run again; and the unsave prompt in a code block
for me to paste into Muse. Put the report file path in your reply.

My input:
<paste the export file path, the links, or your options here>
```

---

## What the agent does with each input

| You give | The agent runs |
|---|---|
| A Muse export `.json` | `check` → `run --dry-run` → ask options → `run` → report |
| Links | `links --collection …` → ask options → report |
| An export plus "raw only, unsave from collection" | options from your words, no questions → `run` → report |
| Nothing useful | asks for the file or the links |

## Examples

- `Use this export: C:\Users\karan\Downloads\Jantar Mantar_2026-12-18_1-25.json. Keep the originals. Unsave from the collection only.`
- `Download these: https://www.instagram.com/reel/…/ and https://www.instagram.com/p/…/ into a collection called Trip.`
- `Just check this file, don't download: C:\…\batch.json`
