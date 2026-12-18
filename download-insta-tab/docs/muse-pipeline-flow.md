# Muse → download → unsave: the loop

```mermaid
flowchart TD
    A["1. You pick a collection<br/>(or 'All saved') + batch size"] --> B["2. Send export prompt to Muse<br/>oldest first, with SKIP list"]
    B --> C["3. Muse writes JSON to Drive<br/>muse-export/1"]
    C --> D["4. Agent runs hybrid.py run file.json<br/>asks you the options"]
    D --> E{"Validate JSON"}
    E -- "bad / paraphrased / wrong order" --> B
    E -- ok --> F["5. Logged-out download per post<br/>no cookies, paced, capped"]
    F --> G["6. Snapshot / collage<br/>per your options"]
    G --> H["7. Report"]
    H --> I["Saved OK: links + files verified on disk"]
    H --> J["Not saved: needs login / deleted / throttled"]
    I --> K["8. Generated 'unsave these' prompt<br/>you paste into Muse"]
    J --> L["Added to SKIP list for next batch"]
    K --> M["9. Muse unsaves<br/>you approve"]
    M --> B
    L --> B
    F -- "401 / 429" --> N["Stop + cooldown<br/>resume later"]
```

## Steps

1. **Pick** the collection and batch size (start with 25).
2. **Prompt Muse** ([muse-export-prompt.md](muse-export-prompt.md)): oldest save first; `SKIP` = shortcodes that failed before.
3. **Muse writes** `insta-exports/<collection>_<date>_<range>.json` to Drive.
4. **Agent runs** `hybrid.py run <file>`; no Muse needed from here on, no session cookies used.
5. **Validate**: schema, oldest-first order, no duplicates, no `…` or narration in text, captions compared with the logged-out fetch. Bad batch: nothing is downloaded, you get a re-ask line.
6. **Download** each post logged-out; skip ones already on disk.
7. **Post-process** per your options.
8. **Report**: saved OK, not saved (with reason), and the unsave prompt.
9. **Unsave in Muse**: paste the prompt, approve.
10. **Repeat** from step 2. The next export starts at "1" again, since the downloaded posts are gone.

## Options (asked up front when run by an agent; flags otherwise)

| Option | Flag | Default |
|---|---|---|
| Keep only the final snapshot (delete originals) | `--delete-originals` | ask |
| Raw media + `.txt` only, no graphics | `--no-post-process` | ask |
| Skip carousel collage | `--no-collage` | off |
| Skip caption graphic | `--no-graphic` | off |
| Output folder | `--output` | config |
| Pacing / caps / cooldown | `--post-delay`, `--max-batch`, `--daily-cap`, `--cooldown-minutes` | config (60/day, 25/batch) |
| Dry run: validate + print plan only | `--dry-run` | off |

## Rules that make it safe

- **Unsave only what is verified on disk.** A post is "saved OK" only if its output file exists and is non-empty.
- **Failures never get unsaved.** They go to `SKIP` so they don't block the front of the queue.
- **Stop on the first 401/429**, cool down, and carry on with the same file later (already-downloaded posts are skipped).
- **Muse permissions:** export runs read-only; switch Instagram to allow actions only for the unsave step.
- **Every run appends to `downloads.jsonl`**: your receipt for what was fetched and when.
