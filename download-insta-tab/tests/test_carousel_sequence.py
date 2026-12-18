"""A carousel with video plays as one sequence: each slide in order, with its own sound.
Uses the real ffmpeg; skipped when ffmpeg is not installed."""

import json
import shutil
import subprocess

import pytest

import carousel_processor as cp

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                                reason="needs ffmpeg and ffprobe")


def _make_clips(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=320x240:r=25",
                    "-f", "lavfi", "-i", "sine=f=440:d=1", "-shortest", "-c:v", "libx264", "-c:a", "aac",
                    str(video)], check=True)
    photo = tmp_path / "photo.jpg"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=320x240",
                    "-frames:v", "1", str(photo)], check=True)
    return video, photo


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", str(path)], check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    kinds = [s["codec_type"] for s in data["streams"]]
    return float(data["format"]["duration"]), kinds


def test_mixed_carousel_is_a_sequence_with_the_video_sound_and_stills_held(tmp_path):
    video, photo = _make_clips(tmp_path)
    slides = [cp.SlideInfo(path=video, is_video=True, index=1),
              cp.SlideInfo(path=photo, is_video=False, index=2)]
    out = cp._build_sequence(slides, tmp_path / "out.mp4", cell_size=320)
    duration, kinds = _probe(out)
    # 1 s of video, then a photo held for STILL_SECONDS.
    assert duration == pytest.approx(1.0 + cp.STILL_SECONDS, abs=0.3)
    assert kinds.count("video") == 1 and kinds.count("audio") == 1


def test_no_grid_is_built_for_video_carousels():
    assert not hasattr(cp, "_build_mixed_grid")
    assert not hasattr(cp, "_build_video_concat")
