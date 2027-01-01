#!/usr/bin/env python3
"""
hybrid.py: download the posts listed in a Muse export, logged out.

Muse (logged in to your Instagram through its own connector) writes one JSON file per batch: the
posts in save order plus their top comments. This script reads that file and downloads each post
with an anonymous instaloader, so no session cookie is ever sent. Captions and media come from
Instagram; comments come from the file.

    python download-insta-tab/hybrid.py check <export.json> [--verify-captions N]
    python download-insta-tab/hybrid.py run   <export.json> [--dry-run] [--delete-originals]
                                              [--no-collage] [--no-graphic]
                                              [--unsave-scope saved|collection] [--output DIR]

`run` writes <output>/<export name>.report.json and prints the unsave prompt to paste back into Muse.
Caps, pacing and the cooldown after an Instagram soft block come from config.toml, as in server.py.
"""

import argparse
import json
import random
import sys
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import instaloader

import server
from muse_export import (Export, ExportError, MusePost, UNSAVE_SCOPES, load_export, safe_folder_name,
                         shortcode_from_url,
                         unsave_prompt)
from pipeline import Downloader, PostRef, PostUnavailable, RequestRefused, Settings

# Muse comments in the same shape pipeline._fetch_comments produces.
ExportComments = tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class RunOptions:
    delete_originals: bool = False
    skip_collage: bool = False
    skip_graphic: bool = False
    post_delay: tuple[float, float] = (6.0, 15.0)
    max_batch: int = 25
    daily_cap: int = 60
    cooldown_minutes: int = 120
    max_process_seconds: float = 0.0  # 0 = no limit (always merge carousels & build snapshots)
    dry_run: bool = False
    unsave_scope: str = "saved"


def assert_anonymous(loader: Any) -> None:
    """hybrid.py only ever downloads logged out. Refuse a loader that carries a login."""
    if getattr(loader.context, "username", None):
        raise RuntimeError("refusing to run: the loader has a login session. hybrid.py only downloads logged out.")


def build_anonymous_loader(output_dir: Path) -> instaloader.Instaloader:
    loader = server.build_loader(output_dir, server.DEFAULT_FILENAME_PATTERN)
    assert_anonymous(loader)
    return loader


def fetch_post(loader: Any) -> Callable[[str], Any]:
    """Fetch by shortcode, logged out."""
    return lambda code: instaloader.Post.from_shortcode(loader.context, code)


def _pipeline_comments(top_comments: tuple[dict[str, Any], ...]) -> ExportComments:
    """Muse comments in the .txt shape. Media-only comments (no text) are dropped: the panel has no text to show."""
    return tuple({"username": c["username"], "text": c["text"], "likes": c["likes"],
                  "timestamp": c["posted_at"]} for c in top_comments if c["text"])


def _refs(export: Export, fetch: Callable[[str], Any]) -> list[PostRef]:
    return [PostRef(p.shortcode, lambda code=p.shortcode: fetch(code), _pipeline_comments(p.top_comments))
            for p in export.posts]


def _settings(output_dir: Path, options: RunOptions) -> Settings:
    return Settings(output_dir=output_dir, skip_collage=options.skip_collage, skip_graphic=options.skip_graphic,
                    delete_originals=options.delete_originals, post_delay=options.post_delay,
                    max_batch=options.max_batch, daily_cap=options.daily_cap,
                    cooldown_seconds=options.cooldown_minutes * 60,
                    max_process_seconds=options.max_process_seconds)


def plan(export: Export, *, output_dir: Path, options: RunOptions) -> dict[str, Any]:
    """What a run would do, without touching Instagram."""
    folder = safe_folder_name(export.collection)
    return {"collection": export.collection, "folder": folder,
            "would_download": [p.shortcode for p in export.posts],
            "unavailable": len(export.unavailable), "options": {
                "delete_originals": options.delete_originals,
                "skip_collage": options.skip_collage,
                "skip_graphic": options.skip_graphic, "unsave_scope": options.unsave_scope}}


def run_export(export: Export, *, output_dir: Path, options: RunOptions, loader: Any,
               fetch: Callable[[str], Any] | None = None,
               sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Download every post in the export, in save order, and report what is safely on disk."""
    assert_anonymous(loader)
    settings = _settings(output_dir, options)
    downloader = Downloader(loader, settings, sleep=sleep)
    folder = safe_folder_name(export.collection)
    allowance = downloader.check_request(len(export.posts))  # raises RequestRefused on cooldown / caps
    fetch = fetch or fetch_post(loader)
    failures: dict[str, str] = {}
    statuses: dict[str, str] = {}

    def guarded_fetch(code: str) -> Any:
        try:
            return fetch(code)
        except instaloader.LoginRequiredException as exc:
            # One post needing a login (private, age-gated) is skipped; it is not an account-level block.
            failures[code] = "needs a login (private or age-gated)"
            raise PostUnavailable(failures[code]) from exc
        except Exception as exc:
            failures[code] = str(exc) or type(exc).__name__
            raise

    def on_progress(event: dict[str, Any]) -> None:
        statuses[event["shortcode"]] = event["status"]

    refs = _refs(export, guarded_fetch)
    result = downloader.run_batch(refs, folder, total=len(refs), on_progress=on_progress, allowance=allowance)
    return build_report(export, folder, result, downloader, failures, statuses, options)


def build_report(export: Export, folder: str, result: dict[str, Any], downloader: Downloader,
                 failures: dict[str, str], statuses: dict[str, str], options: RunOptions) -> dict[str, Any]:
    codes = [p.shortcode for p in export.posts]
    on_disk = set(downloader.downloaded_shortcodes(codes))  # "saved OK" means verified on disk
    saved = [c for c in codes if c in on_disk]
    # Failed: the pipeline reported it, or it was fetched but isn't on disk, or it was the post
    # that hit an Instagram block (no progress event for that one, but a recorded fetch error).
    failed_codes = [c for c in codes if statuses.get(c) == "failed"
                    or (statuses.get(c) == "downloaded" and c not in on_disk)
                    or (c in failures and c not in statuses)]
    failed = [{"shortcode": c, "url": _url(export, c),
               "reason": failures.get(c, "download failed; see downloads.jsonl")} for c in failed_codes]
    not_attempted = [c for c in codes if c not in statuses and c not in failures]
    urls = [_url(export, c) for c in saved]
    return {
        "collection": export.collection, "folder": folder,
        "counts": {"saved": len(saved), "failed": len(failed), "not_attempted": len(not_attempted),
                   "unavailable": len(export.unavailable)},
        "saved": saved, "failed": failed, "not_attempted": not_attempted,
        "unavailable": list(export.unavailable), "aborted": result.get("aborted"),
        "unsave_prompt": unsave_prompt(urls, export.collection, options.unsave_scope) if urls else "",
    }


def _url(export: Export, code: str) -> str:
    return next(p.url for p in export.posts if p.shortcode == code)


def summarise(export: Export) -> dict[str, Any]:
    return {"collection": export.collection, "range": list(export.range), "posts": len(export.posts),
            "with_comments": sum(1 for p in export.posts if p.top_comments),
            "unavailable": len(export.unavailable), "errors": list(export.errors),
            "warnings": list(export.warnings)}


def _normal_caption(text: str | None) -> str | None:
    if text is None:
        return None
    return unicodedata.normalize("NFC", text).replace("\r\n", "\n").strip()


def verify_captions(export: Export, *, fetch: Callable[[str], Any], limit: int,
                    sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Compare Muse's captions with the logged-out captions for the first `limit` posts. An exact
    match is the canary for how far to trust Muse's copied text."""
    checked, matches, mismatches = 0, 0, []
    for index, post in enumerate(export.posts[:limit]):
        if index:
            sleep(random.uniform(6.0, 15.0))
        checked += 1
        if _normal_caption(fetch(post.shortcode).caption) == _normal_caption(post.caption):
            matches += 1
        else:
            mismatches.append(post.shortcode)
    return {"checked": checked, "matches": matches, "mismatches": mismatches}


def links_export(urls: list[str], collection: str) -> Export:
    """A run without a Muse file: one post per Instagram link. Comments aren't available without a
    login, so these posts are saved with an empty comments list."""
    posts, seen = [], set()
    for raw in urls:
        code = shortcode_from_url(raw)
        if code is None:
            raise ExportError(f"not an Instagram post link: {raw}")
        if code in seen:
            continue
        seen.add(code)
        posts.append(MusePost(n=len(posts) + 1, shortcode=code, url=raw, owner="", caption=None,
                              top_comments=()))
    if not posts:
        raise ExportError("no links given")
    name = collection.strip() or "Links"
    return Export(name, (1, len(posts)), tuple(posts), (), (), ())


def ask_options(options: RunOptions, *, input_fn: Callable[[str], str] = input,
                output: Callable[[str], None] = print) -> RunOptions:
    """Ask the run options one at a time. Used by `run --ask` when a person is at the terminal."""
    def yes_no(question: str, default: bool) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            answer = input_fn(f"{question} {hint} ").strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            output("Please answer y or n.")

    delete = yes_no("Delete the original files after building the snapshot (keep only the snapshot)?", False)
    raw_only = yes_no("Save the raw media and .txt only, with no caption graphic or collage?", False)
    if raw_only:
        graphic, collage = False, False
    else:
        graphic = yes_no("Build the caption graphic?", True)
        collage = yes_no("Build the carousel collage?", True)
    everywhere = yes_no("Unsave the posts from everywhere after download (Saved and all collections)?", True)
    return replace(options, delete_originals=delete,
                   skip_graphic=not graphic, skip_collage=not collage,
                   unsave_scope="saved" if everywhere else "collection")


# ── Command line ─────────────────────────────────────────────────────────────

def _config() -> dict[str, Any]:
    return server.load_config(server.DEFAULT_CONFIG) if server.DEFAULT_CONFIG.exists() else {}


def _config_options() -> dict[str, Any]:
    config = _config()
    keys = ("max_batch", "daily_cap", "cooldown_minutes", "post_delay", "max_process_seconds")
    tuned = {k: config[k] for k in keys if k in config}
    if "post_delay" in tuned:
        tuned["post_delay"] = tuple(tuned["post_delay"])
    return tuned


def _add_run_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dry-run", action="store_true", help="print the plan; download nothing")
    parser.add_argument("--ask", action="store_true", help="ask the options one by one at the terminal")
    parser.add_argument("--delete-originals", action="store_true", help="keep only the final _snapshot file")
    parser.add_argument("--no-collage", action="store_true")
    parser.add_argument("--no-graphic", action="store_true")
    parser.add_argument("--unsave-scope", choices=UNSAVE_SCOPES, default="saved",
                        help="how the unsave prompt should unsave (default: saved, i.e. everywhere)")
    parser.add_argument("--output", "-o", type=Path, help="download folder (default: config.toml output)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download Instagram posts logged out, from a Muse export or links.")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate an export file; no network unless --verify-captions")
    check.add_argument("export", type=Path)
    check.add_argument("--verify-captions", type=int, default=0, metavar="N",
                       help="compare Muse's captions with logged-out captions for the first N posts")
    run = sub.add_parser("run", help="download the posts in a Muse export, logged out")
    run.add_argument("export", type=Path)
    _add_run_flags(run)
    links = sub.add_parser("links", help="download Instagram post links directly, logged out")
    links.add_argument("urls", nargs="+", help="post, reel or tv links")
    links.add_argument("--collection", default="Links", help="folder name for these posts (default: Links)")
    _add_run_flags(links)
    return parser


def _run_options(args: argparse.Namespace) -> RunOptions:
    return RunOptions(delete_originals=args.delete_originals,
                      skip_collage=args.no_collage, skip_graphic=args.no_graphic,
                      dry_run=args.dry_run, unsave_scope=args.unsave_scope, **_config_options())


def _output_dir(args: argparse.Namespace) -> Path:
    if args.output:
        return args.output
    return Path(_config().get("output", "."))


def _print_report(report: dict[str, Any]) -> None:
    counts = report["counts"]
    print(f"\nSaved {counts['saved']}, failed {counts['failed']}, not attempted {counts['not_attempted']}, "
          f"unavailable {counts['unavailable']}")
    for item in report["failed"]:
        print(f"  FAILED {item['shortcode']}: {item['reason']}")
    if report["aborted"]:
        print(f"  Stopped early: {report['aborted']}")
    if report["unsave_prompt"]:
        print("\n--- Paste this into Muse to unsave the saved posts ---")
        print(report["unsave_prompt"])


def _run(export: Export, args: argparse.Namespace, report_stem: str) -> int:
    options = _run_options(args)
    output = _output_dir(args)
    if options.dry_run:
        print(json.dumps(plan(export, output_dir=output, options=options), indent=2, ensure_ascii=False))
        return 0
    if args.ask:
        options = ask_options(options)
    try:
        report = run_export(export, output_dir=output, options=options, loader=build_anonymous_loader(output))
    except RequestRefused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 3
    report_path = output / f"{report_stem}.report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _print_report(report)
    print(f"\nReport: {report_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "links":
        try:
            export = links_export(args.urls, args.collection)
        except ExportError as exc:
            print(f"Cannot use these links: {exc}", file=sys.stderr)
            return 2
        stem = f"{safe_folder_name(export.collection)}-links"
    else:
        try:
            export = load_export(args.export)
        except ExportError as exc:
            print(f"Cannot read export: {exc}", file=sys.stderr)
            return 2
        stem = args.export.stem
    print(json.dumps(summarise(export), indent=2, ensure_ascii=False))
    if not export.ok:
        print("\nThe export has problems. Ask Muse to fix these and re-send the file:", file=sys.stderr)
        for error in export.errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    if args.command == "check":
        if args.verify_captions:
            loader = build_anonymous_loader(_output_dir(args))
            print(json.dumps(verify_captions(export, fetch=fetch_post(loader), limit=args.verify_captions),
                             indent=2, ensure_ascii=False))
        return 0
    return _run(export, args, stem)


if __name__ == "__main__":
    sys.exit(main())
