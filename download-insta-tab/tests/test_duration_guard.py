"""Videos longer than max_process_seconds keep their raw file; the caption graphic and collage are skipped."""

import pytest

import carousel_processor as cp
import caption_graphic
import pipeline
from helpers import FakeLoader, make_post


def _downloader(tmp_path, max_seconds):
    settings = pipeline.Settings(output_dir=tmp_path, post_delay=(0.0, 0.0), daily_cap=0,
                                 max_process_seconds=max_seconds)
    return pipeline.Downloader(FakeLoader(tmp_path), settings, sleep=lambda _s: None)


def _reel(tmp_path, seconds):
    folder = tmp_path / "bob"
    folder.mkdir(exist_ok=True)
    media = folder / "bob_AAAAAAAAAAA.mp4"
    media.write_bytes(b"x")
    (folder / "bob_AAAAAAAAAAA.txt").write_text("{}", encoding="utf-8")
    return folder, media


def test_long_video_keeps_raw_and_skips_the_caption_graphic(tmp_path, monkeypatch):
    folder, media = _reel(tmp_path, 1020)
    monkeypatch.setattr(cp, "get_video_duration", lambda _p: 1020.0)

    def must_not_run(*_a, **_k):
        raise AssertionError("no caption graphic for a long video")
    monkeypatch.setattr(caption_graphic, "create_snapshot", must_not_run)

    d = _downloader(tmp_path, max_seconds=180)
    d._snapshot(make_post("AAAAAAAAAAA", "bob"), folder)
    assert media.exists()
    assert (folder / "bob_AAAAAAAAAAA.skipped-long").exists()
    # Counted as done, so the next run doesn't download it again.
    assert d.downloaded_shortcodes(["AAAAAAAAAAA"]) == ["AAAAAAAAAAA"]


def test_short_video_still_gets_its_caption_graphic(tmp_path, monkeypatch):
    folder, _ = _reel(tmp_path, 10)
    monkeypatch.setattr(cp, "get_video_duration", lambda _p: 10.0)
    built = []
    monkeypatch.setattr(caption_graphic, "create_snapshot", lambda *a, **k: built.append(a) or None)
    _downloader(tmp_path, max_seconds=180)._snapshot(make_post("AAAAAAAAAAA", "bob"), folder)
    assert len(built) == 1
    assert not (folder / "bob_AAAAAAAAAAA.skipped-long").exists()


def test_zero_limit_turns_the_guard_off(tmp_path, monkeypatch):
    folder, _ = _reel(tmp_path, 1020)
    monkeypatch.setattr(cp, "get_video_duration", lambda _p: 1020.0)
    built = []
    monkeypatch.setattr(caption_graphic, "create_snapshot", lambda *a, **k: built.append(a) or None)
    _downloader(tmp_path, max_seconds=0)._snapshot(make_post("AAAAAAAAAAA", "bob"), folder)
    assert len(built) == 1


def test_long_carousel_video_keeps_slides_and_writes_the_marker(tmp_path, monkeypatch):
    video = tmp_path / "bob_CCCCCCCCCCC_1.mp4"
    video.write_bytes(b"x")
    photo = tmp_path / "bob_CCCCCCCCCCC_2.jpg"
    photo.write_bytes(b"x")
    slides = [cp.SlideInfo(path=video, is_video=True, index=1), cp.SlideInfo(path=photo, is_video=False, index=2)]
    monkeypatch.setattr(cp, "get_video_duration", lambda _p: 1020.0)

    def must_not_run(*_a, **_k):
        raise AssertionError("no sequence for a long carousel video")
    monkeypatch.setattr(cp, "_build_sequence", must_not_run)

    result = cp.process_carousel_files(slides, shortcode="CCCCCCCCCCC", owner_username="bob",
                                       target_dir=tmp_path, max_seconds=180)
    assert result is None
    assert video.exists() and photo.exists()
    assert (tmp_path / "bob_CCCCCCCCCCC.skipped-long").exists()


@pytest.mark.parametrize("seconds, limit, expected", [(1020, 180, True), (180, 180, False), (10, 180, False),
                                                      (99999, 0, False)])
def test_limit_boundaries(seconds, limit, expected):
    assert cp.over_limit(seconds, limit) is expected
