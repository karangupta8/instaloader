"""Reads and checks the JSON that Muse writes for an export (schema muse-export/1).

Nothing here touches the network. parse_export() reports every problem it finds in
Export.errors instead of stopping at the first, so one run shows the whole list to re-ask Muse with.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA = "muse-export/1"
MAX_TOP_COMMENTS = 6
UNSAVE_SCOPES = ("saved", "collection")

_URL_RE = re.compile(r"^https://(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)/?(?:\?.*)?$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
# Muse describing a comment instead of copying it, e.g. "[media comment, no text]".
_PLACEHOLDER_RE = re.compile(r"^\[.*(comment|no text).*\]$", re.IGNORECASE)
_UNSAFE_FOLDER_CHARS = re.compile(r'[\\/:*?"<>|]')


class ExportError(Exception):
    """The file can't be read as an export at all (not JSON, or not a JSON object)."""


@dataclass(frozen=True)
class MusePost:
    n: int
    shortcode: str
    url: str
    owner: str
    caption: str | None
    top_comments: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class Export:
    collection: str
    range: tuple[int, int]
    posts: tuple[MusePost, ...]
    unavailable: tuple[dict[str, Any], ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def shortcode_from_url(url: object) -> str | None:
    """The shortcode in an Instagram post/reel/tv link, or None if it isn't one."""
    match = _URL_RE.match(url) if isinstance(url, str) else None
    return match.group(1) if match else None


def load_export(path: Path) -> Export:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExportError(f"not valid JSON: {exc}") from exc
    return parse_export(data)


def parse_export(data: object) -> Export:
    if not isinstance(data, dict):
        raise ExportError("the export must be a JSON object")
    errors: list[str] = []
    warnings: list[str] = []
    if data.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r}, got {data.get('schema')!r}")
    collection = data.get("collection")
    if not isinstance(collection, str) or not collection.strip():
        errors.append("collection is missing")
        collection = ""
    low, high = _parse_range(data.get("range"), errors)
    raw_posts = data.get("posts")
    if not isinstance(raw_posts, list):
        errors.append("posts must be a list")
        raw_posts = []
    posts = [p for p in (_parse_post(raw, i, errors, warnings) for i, raw in enumerate(raw_posts, 1)) if p]
    _check_posts(posts, (low, high), errors)
    unavailable = data.get("unavailable")
    return Export(collection.strip(), (low, high), tuple(posts),
                  tuple(unavailable) if isinstance(unavailable, list) else (),
                  tuple(errors), tuple(warnings))


def _parse_range(value: object, errors: list[str]) -> tuple[int, int]:
    if (isinstance(value, list) and len(value) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
            and 1 <= value[0] <= value[1]):
        return value[0], value[1]
    errors.append("range must be [start, end] with 1 <= start <= end")
    return 0, 0


def _parse_post(raw: object, index: int, errors: list[str], warnings: list[str]) -> MusePost | None:
    if not isinstance(raw, dict):
        errors.append(f"posts[{index}] is not an object")
        return None
    n = raw.get("n")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        errors.append(f"posts[{index}]: n must be a whole number >= 1")
        return None
    where = f"post n={n}"
    code = shortcode_from_url(raw.get("url"))
    if code is None:
        errors.append(f"{where}: url is not an Instagram post link")
        return None
    if raw.get("shortcode") != code:
        errors.append(f"{where}: shortcode {raw.get('shortcode')!r} does not match url")
    owner = raw.get("owner_username")
    if not (isinstance(owner, str) and _USERNAME_RE.match(owner)):
        errors.append(f"{where}: owner_username is invalid")
        owner = ""
    # likes, comments_total and posted_at are checked against the schema but not kept: nothing reads them.
    _opt_int(raw.get("likes"), where, "likes", errors)
    _opt_int(raw.get("comments_total"), where, "comments_total", errors)
    return MusePost(
        n=n, shortcode=code, url=raw["url"], owner=owner,
        caption=_check_text(raw.get("caption"), where, "caption", errors, warnings),
        top_comments=_parse_comments(raw.get("top_comments"), where, errors, warnings),
    )


def _parse_comments(raw: object, where: str, errors: list[str],
                    warnings: list[str]) -> tuple[dict[str, Any], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        errors.append(f"{where}: top_comments must be a list")
        return ()
    if len(raw) > MAX_TOP_COMMENTS:
        errors.append(f"{where}: top_comments has {len(raw)} entries, at most {MAX_TOP_COMMENTS} allowed")
    parsed = []
    for i, item in enumerate(raw[:MAX_TOP_COMMENTS], 1):
        if not isinstance(item, dict):
            errors.append(f"{where}: comment {i} is not an object")
            continue
        username = item.get("username")
        if not (isinstance(username, str) and _USERNAME_RE.match(username)):
            errors.append(f"{where}: comment {i} has an invalid username")
            username = ""
        parsed.append({
            "rank": i,
            "username": username,
            "text": _check_text(item.get("text"), where, f"comment {i} text", errors, warnings),
            "likes": _opt_int(item.get("likes"), where, f"comment {i} likes", errors),
            "posted_at": item.get("posted_at") if isinstance(item.get("posted_at"), str) else None,
        })
    return tuple(parsed)


def _check_text(value: object, where: str, field: str, errors: list[str],
                warnings: list[str]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        errors.append(f"{where}: {field} must be text or null")
        return None
    text = unicodedata.normalize("NFC", value)
    if _PLACEHOLDER_RE.match(text.strip()):
        errors.append(f"{where}: {field} is a placeholder, not the copied text: {text!r}")
    elif "\ufffd" in text:
        warnings.append(f"{where}: {field} may have lost characters (contains the replacement character '\ufffd')")
    elif "…" in text:
        warnings.append(f"{where}: {field} may be truncated (contains '…')")
    return text


def _opt_int(value: object, where: str, field: str, errors: list[str]) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    errors.append(f"{where}: {field} must be a whole number or null")
    return None


def _check_posts(posts: list[MusePost], bounds: tuple[int, int], errors: list[str]) -> None:
    low, high = bounds
    seen: set[str] = set()
    for post in posts:
        if post.shortcode in seen:
            errors.append(f"duplicate shortcode {post.shortcode} (n={post.n})")
        seen.add(post.shortcode)
        if high and not low <= post.n <= high:
            errors.append(f"post n={post.n} is outside range [{low}, {high}]")
    for prev, cur in zip(posts, posts[1:]):
        if cur.n <= prev.n:
            errors.append(f"posts out of order: n={cur.n} comes after n={prev.n} (must be oldest first)")
            break


def safe_folder_name(name: str) -> str:
    cleaned = _UNSAFE_FOLDER_CHARS.sub("_", name).strip()
    return cleaned or "unsorted"


def unsave_prompt(urls: list[str], collection: str, scope: str = "saved") -> str:
    """The message to paste back into Muse after a run."""
    if scope == "saved":
        action = "Remove them from my Saved list (this also removes them from every collection)."
    elif scope == "collection":
        action = f"Remove them from the collection '{collection}' only; keep them in Saved."
    else:
        raise ValueError(f"unsave scope must be one of {UNSAVE_SCOPES}, got {scope!r}")
    lines = [f"Unsave these {len(urls)} Instagram posts. {action}",
             "Do not touch any other post or change anything else.", "", *urls, "",
             "Reply with how many you unsaved, and list any URL you could not unsave."]
    return "\n".join(lines)
