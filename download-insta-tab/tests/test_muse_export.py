"""Checks on the JSON Muse writes (schema muse-export/1). No network."""

import json

import pytest

from muse_export import (SCHEMA, ExportError, load_export, parse_export, safe_folder_name,
                         shortcode_from_url, unsave_prompt)


def comment(rank=1, **overrides):
    base = {"rank": rank, "username": f"user{rank}", "text": "nice", "likes": 3,
            "posted_at": None, "is_creator": False, "is_media_only": False}
    return {**base, **overrides}


def post(n, code="Dg-Ln02uQut", **overrides):
    base = {"n": n, "url": f"https://www.instagram.com/reel/{code}/", "shortcode": code,
            "type": "reel", "owner_username": "aviralatit", "posted_at": "2026-12-15T13:54:58",
            "caption": "insufferable🥀 #comedy", "likes": 5295, "comments_total": 131,
            "top_comments": [comment(1)]}
    return {**base, **overrides}


def export(posts, range_=None, **overrides):
    data = {"schema": SCHEMA, "collection": "Jantar Mantar", "range": range_ or [1, len(posts) or 1],
            "generated_at": "2026-12-18T10:00:00", "collection_total_visible": 117,
            "posts": posts, "unavailable": []}
    return {**data, **overrides}


def test_valid_export_parses_in_save_order():
    data = export([post(1, "AAAAAAAAAAA"), post(2, "BBBBBBBBBBB")], range_=[1, 2])
    parsed = parse_export(data)
    assert parsed.errors == ()
    assert [p.shortcode for p in parsed.posts] == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
    assert parsed.posts[0].top_comments[0]["username"] == "user1"


def test_wrong_schema_is_an_error():
    parsed = parse_export(export([post(1)], schema="muse-export/9"))
    assert any("schema" in e for e in parsed.errors)


def test_out_of_order_posts_are_an_error():
    parsed = parse_export(export([post(2, "AAAAAAAAAAA"), post(1, "BBBBBBBBBBB")], range_=[1, 2]))
    assert any("out of order" in e for e in parsed.errors)


def test_duplicate_shortcode_is_an_error():
    parsed = parse_export(export([post(1, "AAAAAAAAAAA"), post(2, "AAAAAAAAAAA")], range_=[1, 2]))
    assert any("duplicate" in e for e in parsed.errors)


def test_shortcode_must_match_url():
    parsed = parse_export(export([post(1, "AAAAAAAAAAA", shortcode="ZZZZZZZZZZZ")]))
    assert any("does not match url" in e for e in parsed.errors)


def test_n_outside_declared_range_is_an_error():
    parsed = parse_export(export([post(3)], range_=[1, 2]))
    assert any("outside range" in e or "range" in e for e in parsed.errors)


def test_more_than_six_comments_is_an_error():
    comments = [comment(i) for i in range(1, 8)]
    parsed = parse_export(export([post(1, top_comments=comments)]))
    assert any("at most 6" in e for e in parsed.errors)


def test_media_placeholder_written_as_text_is_an_error():
    parsed = parse_export(export([post(1, top_comments=[comment(1, text="[media comment, no text]")])]))
    assert any("placeholder" in e for e in parsed.errors)


def test_ellipsis_in_text_is_only_a_warning():
    parsed = parse_export(export([post(1, caption="this was cut off…")]))
    assert parsed.errors == ()
    assert any("truncated" in w for w in parsed.warnings)


def test_media_only_comment_has_null_text_and_is_kept_but_flagged_by_null():
    parsed = parse_export(export([post(1, top_comments=[comment(1, text=None, is_media_only=True)])]))
    assert parsed.errors == ()
    assert parsed.posts[0].top_comments[0]["text"] is None


def test_unavailable_posts_are_listed_not_downloaded():
    unavailable = [{"n": 2, "url": None, "reason": "private"}]
    parsed = parse_export(export([post(1)], range_=[1, 2], unavailable=unavailable))
    assert parsed.errors == ()
    assert len(parsed.posts) == 1
    assert parsed.unavailable == tuple(unavailable)


def test_load_export_reads_a_file(tmp_path):
    path = tmp_path / "e.json"
    path.write_text(json.dumps(export([post(1)])), encoding="utf-8")
    assert load_export(path).collection == "Jantar Mantar"


def test_load_export_rejects_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ExportError, match="not valid JSON"):
        load_export(path)


def test_load_export_rejects_a_non_object(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ExportError):
        load_export(path)


@pytest.mark.parametrize("url, code", [
    ("https://www.instagram.com/reel/Dg-Ln02uQut/", "Dg-Ln02uQut"),
    ("https://instagram.com/p/Dg1q_kgkp1P/?igsh=abc", "Dg1q_kgkp1P"),
    ("https://www.instagram.com/tv/ABC123/", "ABC123"),
    ("https://example.com/reel/Dg-Ln02uQut/", None),
    ("not a url", None),
])
def test_shortcode_from_url(url, code):
    assert shortcode_from_url(url) == code


def test_unsave_prompt_lists_every_url_and_the_scope():
    urls = ["https://www.instagram.com/reel/AAAAAAAAAAA/", "https://www.instagram.com/p/BBBBBBBBBBB/"]
    text = unsave_prompt(urls, "Jantar Mantar", scope="saved")
    assert all(u in text for u in urls)
    assert "Saved" in text and "every collection" in text
    collection_only = unsave_prompt(urls, "Jantar Mantar", scope="collection")
    assert "'Jantar Mantar' only" in collection_only and "keep them in Saved" in collection_only


def test_unsave_prompt_refuses_unknown_scope():
    with pytest.raises(ValueError):
        unsave_prompt(["https://www.instagram.com/p/BBBBBBBBBBB/"], "X", scope="everything")


@pytest.mark.parametrize("name, expected", [
    ("Jantar Mantar", "Jantar Mantar"),
    ("a/b:c*d?", "a_b_c_d_"),
    ("  spaced  ", "spaced"),
    ("", "unsorted"),
])
def test_safe_folder_name(name, expected):
    assert safe_folder_name(name) == expected


def test_replacement_character_is_a_warning_about_lost_text():
    parsed = parse_export(export([post(1, caption="bad � char")]))
    assert parsed.errors == ()
    assert any("lost" in w for w in parsed.warnings)
