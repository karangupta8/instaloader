# Muse → download → unsave: the loop

The diagram is also in [muse-pipeline-flow.mmd](muse-pipeline-flow.mmd). It parses with mermaid 11. If it doesn't render in your viewer, paste that file into https://mermaid.live. The text version below always works.

```mermaid
flowchart TD
    A[Pick collection and batch size and send the export prompt to Muse] --> B[Muse writes export JSON to Drive]
    B --> C[hybrid.py check]
    C -->|errors| D[Re-ask Muse with the listed errors]
    D --> B
    C -->|ok| E[hybrid.py run]
    E --> F[Logged-out download per post]
    F -->|Instagram block 401 or 429| G[Stop and cool down]
    F --> H[Report: saved and failed]
    H -->|failed posts| I[Add their shortcodes to SKIP in the next prompt]
    H -->|saved posts| J[Paste the unsave prompt into Muse]
    I --> A
    J --> A
```

## Text version

1. Pick the collection and batch size (start with 25). Send the export prompt to Muse, with `SKIP` set to any shortcodes that failed last time.
2. Muse writes `<collection>_<date>_<range>.json` to Drive.
3. `hybrid.py check <file>`. If there are errors, send the listed lines back to Muse and go to step 2.
4. `hybrid.py run <file>`. Logged out: no session cookie is read or sent.
5. The report lists saved, failed and not-attempted posts. Saved means the file is on disk.
6. Paste the unsave prompt from the report into Muse. Failed posts go into `SKIP` for next time.
7. Repeat from step 1.

If Instagram pushes back (401 or 429), the run stops, a cooldown starts, and the rest waits for the next run.

## Options

| Option | Flag | Default |
|---|---|---|
| Keep only the final snapshot | `--delete-originals` | off |
| Raw media and `.txt` only, no graphics | `--no-post-process` | off |
| Skip the carousel collage | `--no-collage` | off |
| Skip the caption graphic | `--no-graphic` | off |
| What the unsave prompt removes | `--unsave-scope saved` or `collection` | saved |
| Print the plan only | `--dry-run` | off |
| Caps, pacing, cooldown | `config.toml` | 25 per batch, 60 a day, 120 min cooldown |

## Rules

- **Unsave only what is on disk.** A post counts as saved only if its file exists after the run.
- **Failures never get unsaved.** They go into `SKIP` so they come back next time.
- **Stop on the first 401 or 429**, then cool down. Downloaded posts are skipped on the next run.
- **Muse stays read-only for exports.** Allow actions only for the unsave step.
- **Every run is logged** to `downloads.jsonl`, and the report is saved next to it as `<export name>.report.json`.
