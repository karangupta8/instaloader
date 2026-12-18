"""hybrid.py: running a Muse export logged out. Fakes only; nothing touches Instagram."""

import json
from pathlib import Path
from types import SimpleNamespace

import instaloader
import pytest

import hybrid
from hybrid import RunOptions
from muse_export import ExportError, parse_export
from pipeline import RequestRefused
from helpers import make_post


class AnonymousContext(SimpleNamespace):
    username = None


class FakeAnonymousLoader:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.context = AnonymousContext()
        self.downloaded: list[str] = []

    def download_post(self, post, target):
        folder = self.output_dir / target
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{post.owner_username}_{post.shortcode}.jpg").write_bytes(b"x")
        self.downloaded.append(post.shortcode)


def muse_post(n, code, **overrides):
    base = {"n": n, "url": f"https://www.instagram.com/reel/{code}/", "shortcode": code,
            "type": "reel", "owner_username": "bob", "posted_at": None,
            "caption": f"caption {code}", "likes": 1, "comments_total": 2,
            "top_comments": [{"rank": 1, "username": "carol", "text": f"verbatim {code} 🔥",
                              "likes": 9, "posted_at": None, "is_creator": False,
                              "is_media_only": False}]}
    return {**base, **overrides}


def make_export(posts, collection="Jantar Mantar"):
    data = {"schema": "muse-export/1", "collection": collection, "range": [1, len(posts)],
            "generated_at": "2026-12-18T10:00:00", "collection_total_visible": 117,
            "posts": posts, "unavailable": []}
    return parse_export(data)


def opts(**overrides):
    base = dict(skip_graphic=True, skip_collage=True, post_delay=(0.0, 0.0), max_batch=50, daily_cap=0,
                cooldown_minutes=120)
    return RunOptions(**{**base, **overrides})


def run(export, tmp_path, fetch, **overrides):
    loader = FakeAnonymousLoader(tmp_path)
    report = hybrid.run_export(export, output_dir=tmp_path, options=opts(**overrides), loader=loader,
                               fetch=fetch, sleep=lambda _s: None)
    return report, loader


def fetcher(posts_by_code, fail=None):
    fail = fail or {}

    def fetch(code):
        if code in fail:
            raise fail[code]
        return make_post(code, posts_by_code.get(code, "bob"))
    return fetch


def test_refuses_a_loader_that_has_a_login(tmp_path):
    class LoggedIn(SimpleNamespace):
        username = "someone"
    loader = FakeAnonymousLoader(tmp_path)
    loader.context = LoggedIn()
    with pytest.raises(RuntimeError, match="logged out"):
        hybrid.assert_anonymous(loader)


def test_downloads_in_save_order_using_muse_comments_and_never_fetches_comments(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB")])

    def must_not_be_called(*_a, **_k):
        raise AssertionError("get_comments must not be called: Muse supplied the comments")

    def fetch(code):
        post = make_post(code, "bob")
        post.get_comments = must_not_be_called
        return post

    report, loader = run(export, tmp_path, fetch)
    assert loader.downloaded == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
    txt = json.loads((tmp_path / "Jantar Mantar" / "bob_AAAAAAAAAAA.txt").read_text(encoding="utf-8"))
    assert txt["top_comments"][0]["text"] == "verbatim AAAAAAAAAAA 🔥"
    assert report["saved"] == ["AAAAAAAAAAA", "BBBBBBBBBBB"]


def test_a_post_that_needs_login_is_skipped_and_does_not_stop_the_batch(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB"),
                          muse_post(3, "CCCCCCCCCCC")])
    login = instaloader.LoginRequiredException("Login required to access comments of a post.")
    report, _ = run(export, tmp_path, fetcher({}, fail={"AAAAAAAAAAA": login}))
    assert report["saved"] == ["BBBBBBBBBBB", "CCCCCCCCCCC"]
    assert report["failed"][0]["shortcode"] == "AAAAAAAAAAA"
    assert "login" in report["failed"][0]["reason"]
    assert report["aborted"] is None


def test_instagram_soft_block_stops_the_batch_and_starts_cooldown(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB"),
                          muse_post(3, "CCCCCCCCCCC")])
    block = instaloader.ConnectionException(
        '401 Unauthorized - "fail" status, message "Please wait a few minutes before you try again."')
    report, loader = run(export, tmp_path, fetcher({}, fail={"BBBBBBBBBBB": block}))
    assert report["saved"] == ["AAAAAAAAAAA"]
    assert report["not_attempted"] == ["CCCCCCCCCCC"]
    assert report["aborted"]
    assert (tmp_path / ".ig-dl-state.json").exists()
    assert loader.downloaded == ["AAAAAAAAAAA"]


def test_failed_posts_are_not_offered_for_unsaving(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB")])
    gone = instaloader.QueryReturnedNotFoundException("Post does not exist.")
    report, _ = run(export, tmp_path, fetcher({}, fail={"BBBBBBBBBBB": gone}))
    assert report["saved"] == ["AAAAAAAAAAA"]
    assert "AAAAAAAAAAA" in report["unsave_prompt"]
    assert "BBBBBBBBBBB" not in report["unsave_prompt"]


def test_post_already_on_disk_counts_as_saved_without_downloading(tmp_path):
    folder = tmp_path / "Jantar Mantar"
    folder.mkdir()
    (folder / "bob_AAAAAAAAAAA.jpg").write_bytes(b"x")
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB")])
    report, loader = run(export, tmp_path, fetcher({}))
    assert loader.downloaded == ["BBBBBBBBBBB"]
    assert report["saved"] == ["AAAAAAAAAAA", "BBBBBBBBBBB"]


def test_daily_cap_leaves_the_rest_not_attempted(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB"),
                          muse_post(3, "CCCCCCCCCCC")])
    report, loader = run(export, tmp_path, fetcher({}), daily_cap=2)
    assert loader.downloaded == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
    assert report["not_attempted"] == ["CCCCCCCCCCC"]


def test_over_the_batch_limit_is_refused_before_any_download(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB")])
    with pytest.raises(RequestRefused):
        run(export, tmp_path, fetcher({}), max_batch=1)
    assert not (tmp_path / "Jantar Mantar").exists()


def test_unsave_prompt_scope_follows_the_option(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA")])
    report, _ = run(export, tmp_path, fetcher({}), unsave_scope="collection")
    assert "'Jantar Mantar' only" in report["unsave_prompt"]


def test_dry_run_plans_without_fetching(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA"), muse_post(2, "BBBBBBBBBBB")])
    plan = hybrid.plan(export, output_dir=tmp_path, options=opts())
    assert plan["would_download"] == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
    assert plan["folder"] == "Jantar Mantar"
    assert not (tmp_path / "Jantar Mantar").exists()


def test_check_reports_comment_and_warning_counts(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA", caption="cut…"), muse_post(2, "BBBBBBBBBBB", top_comments=[])])
    summary = hybrid.summarise(export)
    assert summary["posts"] == 2
    assert summary["with_comments"] == 1
    assert summary["errors"] == []
    assert any("truncated" in w for w in summary["warnings"])


def test_caption_check_counts_exact_matches(tmp_path):
    export = make_export([muse_post(1, "AAAAAAAAAAA", caption="same"),
                          muse_post(2, "BBBBBBBBBBB", caption="muse said this")])
    logged_out = {"AAAAAAAAAAA": "same", "BBBBBBBBBBB": "the real caption"}
    result = hybrid.verify_captions(export, fetch=lambda code: SimpleNamespace(caption=logged_out[code]),
                                    limit=2, sleep=lambda _s: None)
    assert result == {"checked": 2, "matches": 1, "mismatches": ["BBBBBBBBBBB"]}


def test_links_export_builds_one_post_per_unique_shortcode():
    export = hybrid.links_export(["https://www.instagram.com/reel/AAAAAAAAAAA/",
                                  "https://instagram.com/p/BBBBBBBBBBB/?igsh=x",
                                  "https://www.instagram.com/p/AAAAAAAAAAA/"], "Links")
    assert [p.shortcode for p in export.posts] == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
    assert [p.n for p in export.posts] == [1, 2]
    assert export.collection == "Links"
    assert all(p.top_comments == () for p in export.posts)


def test_links_export_rejects_non_instagram_links():
    with pytest.raises(ExportError, match="not an Instagram post link"):
        hybrid.links_export(["https://example.com/x"], "Links")


def test_links_run_writes_no_comments_because_they_need_a_login(tmp_path):
    export = hybrid.links_export(["https://www.instagram.com/p/AAAAAAAAAAA/"], "Links")
    report, _ = run(export, tmp_path, fetcher({}))
    txt = json.loads((tmp_path / "Links" / "bob_AAAAAAAAAAA.txt").read_text(encoding="utf-8"))
    assert txt["top_comments"] == []
    assert report["saved"] == ["AAAAAAAAAAA"]


def test_ask_options_follows_the_answers():
    answers = iter(["y", "n", "n", "y", "n"])  # delete, raw only, graphic, collage, unsave everywhere
    out: list[str] = []
    result = hybrid.ask_options(opts(), input_fn=lambda _p: next(answers), output=out.append)
    assert result.delete_originals is True
    assert result.skip_graphic is True and result.skip_collage is False
    assert result.unsave_scope == "collection"


def test_ask_options_raw_only_skips_the_graphic_questions():
    answers = iter(["n", "y", "y"])  # delete, raw only, unsave everywhere: no graphic or collage question
    result = hybrid.ask_options(opts(), input_fn=lambda _p: next(answers), output=lambda _m: None)
    assert result.skip_graphic is True and result.skip_collage is True
    assert result.unsave_scope == "saved"


def test_ask_options_reprompts_on_an_unclear_answer():
    answers = iter(["maybe", "n", "n", "n", "n", "y"])
    out: list[str] = []
    result = hybrid.ask_options(opts(), input_fn=lambda _p: next(answers), output=out.append)
    assert any("Please answer" in m for m in out)
    assert result.delete_originals is False


def test_length_limit_from_options_reaches_the_pipeline_settings(tmp_path):
    settings = hybrid._settings(tmp_path, RunOptions(max_process_seconds=60))
    assert settings.max_process_seconds == 60
