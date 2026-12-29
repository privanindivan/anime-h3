"""End-to-end checks use only FFmpeg's built-in video and sine sources."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from m2a.chain_cut import find_cuts
from m2a.post_cut import srt_time, subtitles

ROOT = Path(__file__).resolve().parents[1]


def cli(tool, *args):
    return subprocess.check_output([sys.executable, "-m", f"m2a.{tool}", *args], cwd=ROOT, text=True)


@pytest.mark.parametrize("tool", ["post_cut", "chain_cut"])
def test_help(tool):
    assert "--out" in cli(tool, "--help")


def test_cut_windows():
    assert find_cuts([0]*30, [1, 1, 1], 20) == [10, 20]
    assert find_cuts([0, 0, 9, 0, 0, 0], [1, 1], 1) == [2]
    with pytest.raises(ValueError):
        find_cuts([0], [1, 1], 0)


def test_cue_boundaries():
    assert srt_time(3599.9999) == "01:00:00,000"
    prompt = ("At 00:00.000 <Subject 1> (guide) says <d>[English] Go!</d> "
              "At 00:01.000 the guide whispers <d>[English] Wait.</d>")
    assert list(subtitles(prompt, {}, 2, 1.5, 1)) == [
        ("00:00:02,000", "00:00:02,880", "Go!"),
        ("00:00:03,000", "00:00:03,500", "Wait.")]


def test_example_dialogue_uses_speech_time():
    prompt = (ROOT / "examples" / "S1.txt").read_text(encoding="utf-8")
    assert list(subtitles(prompt, {}, 0, 10, 1)) == [
        ("00:00:04,500", "00:00:07,100", "The reel!")]
    short = "At 00:02.000, the camera cuts to a face. At 00:03.000 she says <d>[English] Go!</d>"
    assert next(subtitles(short, {}, 0, 10, 1))[0] == "00:00:03,000"


def test_split_and_finish(tmp_path):
    source = tmp_path / "test chain.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=black:s=160x90:r=24:d=1[b];color=white:s=160x90:r=24:d=1[w];"
                    "[b][w]concat=n=2:v=1:a=0", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2.1", "-c:v", "libx264", "-c:a", "aac", source],
                   check=True)
    cli("chain_cut", source, "--durations", "0.8", "1.2", "--out", tmp_path, "--per", "1")
    assert json.loads((tmp_path / "scene_bounds.json").read_text()) == {"S1": [0, 1], "S2": [1, 2]}
    with Image.open(tmp_path / "sheet.jpg") as sheet:
        assert sheet.size == (320, 360)
        assert sheet.getpixel((160, 90))[0] < 10
        assert sheet.getpixel((160, 270))[0] > 245
    (tmp_path / "S1.txt").write_text("", encoding="utf-8")
    (tmp_path / "S2.txt").write_text("At 00:00.200 the pilot says <d>[English] Up!</d>", encoding="utf-8")
    tr = tmp_path / "lines.json"
    tr.write_text('{"Up!": "Arriba!"}', encoding="utf-8")
    output = tmp_path / "finished cut.mp4"
    cli("post_cut", "--scenes", tmp_path / "scenes", "--order", "S1", "S2",
        "--prompts", tmp_path, "--tr", tr, "--scene-speed", "S1=2", "--speed", "0.5",
        "--width", "160", "--height", "90", "--out", output)
    assert "00:00:01,400 --> 00:00:03,000\nArriba!" in output.with_suffix(".srt").read_text()
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", output]))["streams"]
    assert [s["codec_type"] for s in streams] == ["video", "audio"]
    for stream in streams:
        assert float(stream["duration"]) == pytest.approx(3, abs=0.05)


def test_silent_source(tmp_path):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=s=128x96:r=24:d=0.5", tmp_path / "silent.mp4"], check=True)
    cli("chain_cut", tmp_path / "silent.mp4", "--durations", "0.5", "--out", tmp_path)
    cli("post_cut", "--scenes", tmp_path / "scenes", "--order", "S1",
        "--width", "160", "--height", "90", "--out", tmp_path / "final.mp4")
    assert (tmp_path / "final.mp4").stat().st_size > 0
