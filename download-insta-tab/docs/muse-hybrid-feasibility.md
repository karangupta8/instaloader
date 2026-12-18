# Feasibility study: Muse + logged-out downloads (v2)

*Revised 2026-12-18 after a live test with instaloader 4.16.1. v1 assumed Muse was invite-only and expected a Muse CLI that could reach Instagram. Both points are corrected below.*

## The plan

```
 ① Muse (app / muse.ai; has your Instagram connector)
    prompt: docs/muse-export-prompt.md, "posts 1-25 of collection X"
    → writes  insta-exports/<collection>_<date>_<range>.json  to Google Drive
                       │
                       ▼  (Drive for Desktop syncs it to a local folder)
 ② hybrid.py  (run by you, Claude Code, or Muse Code CLI as the orchestrator)
    a. validate the JSON
    b. per post, logged-out instaloader: Post.from_shortcode
       → caption, owner, date, type and FRESH media URLs (no cookies)
    c. download media; use Muse's top comments for the caption panel
    d. existing snapshot / collage / delete-originals; files stamped in collection order
    e. existing guards: pacing, max_batch, daily_cap, cooldown on 401/429
```

**Instagram sees two things:**

- your own Meta agent reading your saves, which is first-party;
- an anonymous visitor viewing public posts.

No third-party code ever uses your session.

## Verdict

| | v1 | **v2** | Why it changed |
|---|---|---|---|
| Feasible | Yes, if partly manual | **Yes** | Live test: logged-out 4.16.1 returns everything the pipeline needs except comments, and comments are exactly what Muse provides. |
| Automation | Copy/paste per batch | **One manual action per batch** (send the prompt in Muse). Everything after the Drive file is scripted. | Using Drive as the hand-off removes the copy/paste. |
| Account safety | Probably much safer | **Much safer than today** | Session cookies never leave the browser. The only logged-in traffic is Meta's own agent. |
| Sustainability | Medium-low | **Medium** | Muse is generally available (including India, where you use it), so it isn't a beta-only feature. Both halves can still change without notice, but each failure is loud and safe (see Breakage points). |

---

## What we need from a post, and who can supply it

This is what the current pipeline actually uses: `pipeline.py` `_save_metadata` / `_process_post`, plus `caption_graphic.py` and `carousel_processor.py`. Fields it doesn't use are marked *extra*.

The logged-out column comes from a live test on **2026-12-18** with instaloader **4.16.1**, no cookies, on two of your saved posts: `Dg-Ln02uQut` (reel) and `Dg1q_kgkp1P` (16-slide carousel). The Muse column comes from your transcript.

| # | Field | Pipeline uses it for | Logged-out instaloader 4.16.1 | Muse | **Take it from** |
|---|---|---|---|---|---|
| 1 | Post URL / shortcode | everything | — (it's the input) | ✅ gives links | **Muse** |
| 2 | Collection membership + order | folder; file mtime order | ❌ needs login | ✅ (and keeps Saved order, per transcript) | **Muse** |
| 3 | Owner username | file names, panel | ✅ `aviralatit` | ✅ | **instaloader** (exact) |
| 4 | Caption | caption panel | ✅ full text, emoji included | ⚠️ summarised in transcript (`…`, condensed hashtags) | **instaloader**; Muse's copy only to measure its fidelity |
| 5 | Media: video / image | the snapshot itself | ✅ fresh signed CDN URLs | ❌ no media access | **instaloader** |
| 6 | Carousel slides | collage | ✅ 16/16 nodes | ❌ | **instaloader** |
| 7 | Type (reel / photo / carousel) | carousel branch | ✅ `GraphVideo` / `GraphSidecar` | ✅ | instaloader |
| 8 | Post date | default mtime (overwritten by order stamp) | ✅ | ✅ (likely) | instaloader |
| 9 | **Top 5 comments**: user, text | caption panel | ❌ **`LoginRequiredException`** | ✅ with like counts | **Muse (only source)** |
| 10 | Comment likes | stored in `.txt` | ❌ | ✅ | Muse |
| 11 | Comment timestamp | stored in `.txt` | ❌ | ❓ not shown yet; asked for in the prompt | Muse (optional) |
| 12 | Like count | *extra* | ✅ 5,295 | ❓ | instaloader |
| 13 | Comment count | *extra* | ✅ 131 (Muse said 127, 3 days earlier) | ✅ | instaloader |
| 14 | Hashtags / mentions / tagged users | *extra* | ✅ | partial | instaloader |
| 15 | Alt text (accessibility caption) | *extra* | ✅ | ❌ | instaloader |
| 16 | Video views / plays / duration | *extra* | ❌ returns `None` | ❓ | — (not needed) |

**What this means:** Muse is needed for exactly **two** things, the **list (with order)** and the **top comments**. Everything else comes from instaloader without login, and it's exact. That's good news for data quality: the field where Muse was seen paraphrasing (captions) never has to come from Muse.

---

## Breakage points

You asked whether I see anything else. I don't see a blocker, but there are eight places it can go wrong, mostly small:

| # | Where | What happens | Severity | Handling |
|---|---|---|---|---|
| 1 | **Step ①: the prompt is sent by hand** | The Muse that sees Instagram has no CLI or API. The Muse Code CLI can orchestrate step ② but **cannot** run step ①, because it has no Instagram connector. | Design limit, not a bug | One prompt per batch, about 1 minute. If Muse supports recurring tasks ("every Sunday export new saves"), that would remove even this; worth checking in the app. |
| 2 | **Comment fidelity** | Muse may paraphrase comments, as it did in the transcript ("a mock out-of-office auto-reply…"). There is no logged-out source to check comments against. | **Medium. The main unknown** | Strict verbatim prompt. Caption-match rate (Muse vs instaloader) as a canary. Validator rejects `…`, `[media comment…]`-style narration and empty fields. Run the fidelity test first. |
| 3 | **Long replies get cut short** | 50 posts × caption + 5 comments is a lot of text, and LLMs shorten when output is long. | Medium | Start at 25 per batch. The prompt tells Muse to stop at a complete post and report where to continue. The validator checks `range` against `n`. |
| 4 | **Muse → Drive write** | Not verified that Muse's Drive connector can *create* a file. | Unknown, easy to test | Fallback: Muse replies with the JSON in chat and you save it, or it emails it. The rest is unchanged. |
| 5 | **Saves from private accounts you follow** | Muse sees them (you can), but a logged-out fetch **can't**, nor 18+ / age-gated posts. | Low-medium (how many depends on your saves) | Report them as `needs_login` and skip. Optionally download those few with the existing logged-in extension, under its caps. |
| 6 | **Logged-out throttling from your home IP** | Instagram throttles anonymous traffic per IP. One report saw 429s every ~6 posts. Logged-out access broke for days in Oct-Nov 2026 until 4.16 shipped. | Medium | Existing guards abort on the first 401/429 and cool down. Low `daily_cap`. Optionally run over a phone hotspot so throttling never touches the IP your phone's Instagram uses. |
| 7 | **Expiring media links** | CDN URLs are signed and expire within hours to days. | Avoided by design | Never take media URLs from Muse; instaloader fetches fresh ones at download time. |
| 8 | **Meta changes Muse or Instagram** | Connector scope, output behaviour or logged-out endpoints change. | Medium over a year | Upstream instaloader fixes logged-out breakage within weeks (it did in Oct-Nov). The JSON schema is versioned (`muse-export/1`). A failed Muse step changes nothing on disk. |

Posts that were removed or made private (the ~164 not returned) are invisible to you, to Muse and to logged-out access alike. That's simply the true state of those saves, not a gap in this design.

### Why this is safer than what we run today

| | Today (extension + logged-in instaloader) | Hybrid |
|---|---|---|
| Requests with your session | Every request (metadata, comments, media) | **None** from our code |
| Track record | Account restricted on 2026-10-24 after ~12 posts | Muse did ~800 collection writes in one session with no issue (one data point) |
| What a block costs | Account restriction / checkpoint | Anonymous IP cooldown; the account is not involved |

---

## Repo changes done for this

- **instaloader updated 4.15.3 → 4.16.1** (merged upstream `v4.16.1`). This brings the logged-out fixes:
  - Post metadata through `api/graphql` when not logged in;
  - `Post._obtain_metadata` / `Profile` fixes when not logged in;
  - the iPhone comments bearer-token fix.
- **Compatibility fix in `session.py`:** 4.16 makes `context.user_id` read-only, derived from the `ds_user_id` cookie. `authenticate()` now loads `ds_user_id`, parsed from `sessionid`, into the session instead of setting `user_id`. All 80 tests pass.
- **Caps:**
  - `config.example.toml` lowered to `max_batch = 50`, `daily_cap = 100`;
  - your `config.toml` is unchanged and already stricter (25 / 60);
  - the code default is 100.
- **Prompt:** [muse-export-prompt.md](muse-export-prompt.md).

## Build plan (after the fidelity test passes)

1. `muse_export.py`: load and validate `muse-export/1` files: schema, `n` order, verbatim heuristics, duplicate shortcodes.
2. `hybrid.py` with three commands:
   - `check <file>`: logged-out caption diff against Muse's captions, plus a count of posts that need login;
   - `run <file|folder>`: download through the existing `DownloadPipeline` with an **anonymous** loader;
   - `watch <drive folder>`: picks up new export files as they sync.
3. Small change in `pipeline.py`: `_save_metadata` takes comments from the export instead of `post.get_comments()` when they are provided, so the snapshot and collage code is reused unchanged.
4. Folders: `<output>/<collection>/`, files stamped in collection order (`n`), and the existing ✓ already-downloaded check, so re-runs are free.
5. Tests for the validator and for the anonymous loader never carrying a `sessionid`.

## Validate first (about 15 minutes)

1. **Done:** logged-out metadata works on 4.16.1 (2/2 posts; comments correctly refused).
2. Run the prompt for posts 1-5 of a small collection, and check that the Drive file appears.
3. Compare captions and comments word for word for 3 posts. *Go if* comments are verbatim.
4. Repeat with 25 posts. *Go if* nothing is cut short or summarised.
5. Download 10 posts logged-out at current pacing. *Go if* there's no 429; note the first one if any.

---

## Sources

- Meta newsroom, *Introducing Muse* (2026-09): https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/amp/
- Engadget, *Meta is bringing Muse to Instagram* (2026-11-24): https://www.engadget.com/2326663/meta-is-bringing-muse-to-instagram/
- TechCrunch, *Muse in Instagram DMs*: https://techcrunch.com/2026/11/24/meta-brings-its-muse-ai-assistant-directly-into-instagram-dms/
- Meta developer blog, *Muse Code: new plans and features*: https://dev.meta.ai/resources/blog/muse-code-new-plans-and-features/
- innFactory, *Muse Code harness explained*: https://innfactory.ai/en/ai-harness/muse/
- Meta Help, *How Muse works with Connectors*: https://www.meta.com/help/superintelligence/1687253048996149/
- Built with Muse, Instagram connector: https://builtwithmuse.com/blog/muse-instagram-connector
- instaloader #2794, logged-out 401s, fixed by 4.16: https://github.com/instaloader/instaloader/issues/2794
- instaloader v4.16.1 release (`Fix Post._obtain_metadata when not logged in`): https://github.com/instaloader/instaloader/releases
- Your Muse transcript (2026-12): availability, collection actions, 941/1,105 visible, caption/comment paraphrasing.
