"""A finished output appears under its final name only when the write completed."""

import pytest

import atomic_output
import caption_graphic
import pipeline
from helpers import FakeLoader, make_post


def test_success_renames_the_temp_file_onto_the_final_name(tmp_path):
    final = tmp_path / "bob_AAAAAAAAAAA_snapshot.jpg"
    with atomic_output.partial_output(final) as temp:
        temp.write_bytes(b"complete")
        assert not final.exists()
    assert final.read_bytes() == b"complete"
    assert not any(atomic_output.is_partial(p.name) for p in tmp_path.iterdir())


def test_failure_leaves_no_final_file_and_no_temp_file(tmp_path):
    final = tmp_path / "bob_AAAAAAAAAAA_snapshot.mp4"
    with pytest.raises(RuntimeError):
        with atomic_output.partial_output(final) as temp:
            temp.write_bytes(b"half")
            raise RuntimeError("ffmpeg died")
    assert not final.exists()
    assert list(tmp_path.iterdir()) == []


def test_a_killed_run_leftover_does_not_count_as_downloaded(tmp_path):
    folder = tmp_path / "bob"
    folder.mkdir()
    (folder / "bob_AAAAAAAAAAA.mp4").write_bytes(b"raw")
    (folder / ".partial-bob_AAAAAAAAAAA_snapshot.mp4").write_bytes(b"half-written")
    settings = pipeline.Settings(output_dir=tmp_path, post_delay=(0.0, 0.0), daily_cap=0)
    d = pipeline.Downloader(FakeLoader(tmp_path), settings, sleep=lambda _s: None)
    # The raw file has no snapshot yet, so the post is not done; the half-written snapshot must not count.
    assert d.downloaded_shortcodes(["AAAAAAAAAAA"]) == []


def test_caption_snapshot_only_appears_when_complete(tmp_path, monkeypatch):
    media = tmp_path / "bob_AAAAAAAAAAA.jpg"
    media.write_bytes(b"x")
    txt = tmp_path / "bob_AAAAAAAAAAA.txt"
    txt.write_text('{"caption": "hi", "top_comments": []}', encoding="utf-8")
    out = tmp_path / "bob_AAAAAAAAAAA_snapshot.jpg"

    def dies_midway(media_path, txt_path, temp):
        temp.write_bytes(b"half")
        raise caption_graphic.CaptionGraphicError("killed")
    monkeypatch.setattr(caption_graphic, "append_panel_to_image", dies_midway)
    with pytest.raises(caption_graphic.CaptionGraphicError):
        caption_graphic.create_snapshot(media, txt, out)
    assert not out.exists()
    assert not any(atomic_output.is_partial(p.name) for p in tmp_path.iterdir())
