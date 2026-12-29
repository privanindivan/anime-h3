"""Delivery pass with ffmpeg: concat parts, speed, loudness, subs, watermark.

    python -m m2a.post out.mp4 part1.mp4 part2.mp4 ... [--speed 1.15] [--srt cut.srt] [--mark "mysite.com"]
"""
from __future__ import annotations

import argparse
import math
import subprocess
import tempfile
from pathlib import Path


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def atempo_chain(speed: float) -> str:
    """atempo accepts 0.5-2.0 per stage; chain stages for larger factors."""
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("speed must be positive and finite")
    stages, s = [], speed
    while s > 2.0:
        stages.append(2.0); s /= 2.0
    while s < 0.5:
        stages.append(0.5); s /= 0.5
    stages.append(s)
    return ",".join(f"atempo={x:.4f}" for x in stages)


def video_filter(speed: float, srt: Path | None, mark: str | None) -> str:
    f = [f"setpts=PTS/{speed:.4f}"]
    if srt:
        filename = srt.as_posix().replace(":", r"\:")
        f.append(f"subtitles='{filename}'")
    if mark:
        f.append(f"drawtext=text='{mark}':x=w-tw-24:y=20:fontsize=22:fontcolor=white@0.7:borderw=2")
    return ",".join(f)


def deliver(parts: list[Path], out: Path, *, speed: float = 1.0,
            srt: Path | None = None, mark: str | None = None, lufs: float = -14.0) -> Path:
    with tempfile.TemporaryDirectory() as td:
        lst = Path(td) / "list.txt"
        lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts))
        joined = Path(td) / "joined.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        run(["ffmpeg", "-y", "-i", str(joined),
             "-vf", video_filter(speed, srt, mark),
             "-af", f"{atempo_chain(speed)},loudnorm=I={lufs}:TP=-1.5:LRA=11",
             "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", str(out)])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="concat + speed + loudness + subs + watermark")
    ap.add_argument("out", type=Path)
    ap.add_argument("parts", nargs="+", type=Path)
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--srt", type=Path)
    ap.add_argument("--mark")
    a = ap.parse_args()
    deliver(a.parts, a.out, speed=a.speed, srt=a.srt, mark=a.mark)
    print(f"{a.out}  {duration(a.out):.1f} s")


if __name__ == "__main__":
    main()
