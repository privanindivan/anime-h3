import shutil
import subprocess

import pytest

from m2a.post import atempo_chain, deliver, duration
from m2a.review import contact_sheet, timestamps
from m2a.subs import build_srt, fmt

FFMPEG = shutil.which("ffmpeg") is not None


def test_fmt():
    assert fmt(3725.5) == "01:02:05,500"


def test_srt_offsets_and_speed():
    srt = build_srt([(10, ["a"]), (10, ["b", "c"])], speed=2.0)
    assert "00:00:05,000 --> " in srt      # part 2 starts at 10 s / 2
    assert srt.count("-->") == 3


def test_srt_short_onsets_and_dense_cues():
    srt = build_srt([(4, ["a", "b", "c"]), (2, ["d"])], speed=2, onsets={0: [0, 2.5]})
    cues = [line.split(" --> ") for line in srt.splitlines() if "-->" in line]
    assert len(cues) == 4
    assert cues[1][0] == "00:00:01,250"
    assert all(start < end for start, end in cues)
    assert all(a[1] <= b[0] for a, b in zip(cues, cues[1:]))


def test_srt_min_duration():
    srt = build_srt([(10, ["a", "b"])], min_s=2.0)
    first = srt.split("\n")[1]
    assert first.startswith("00:00:00,000 --> 00:00:04")


def test_atempo_chain_splits_big_factors():
    assert atempo_chain(3.0).count("atempo") == 2


@pytest.mark.parametrize("speed", [0, -1, float("inf"), float("nan")])
def test_invalid_speed_is_rejected(speed):
    with pytest.raises(ValueError):
        atempo_chain(speed)


def test_timestamps_inside_clip():
    ts = timestamps(10, 3)
    assert ts == [2.5, 5.0, 7.5]


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_deliver_and_sheet(tmp_path):
    parts = []
    for i in range(2):
        p = tmp_path / f"p{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=2",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                        "-shortest", "-c:v", "libx264", "-c:a", "aac", str(p)],
                       check=True, capture_output=True)
        parts.append(p)
    out = deliver(parts, tmp_path / "cut.mp4", speed=2.0)
    assert abs(duration(out) - 2.0) < 0.3
    sheet = contact_sheet(parts, tmp_path / "sheet.jpg", frames=2, cols=2)
    assert sheet.exists()
