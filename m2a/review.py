"""Contact sheets for QA: a few frames per clip, labelled, in a grid.

    python -m m2a.review sheet.jpg clips/*.mp4 [--frames 3] [--cols 3]
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from .post import duration


def grab(clip: Path, t: float, out: Path, width: int = 320) -> Image.Image:
    subprocess.run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1",
                    "-vf", f"scale={width}:-2", str(out)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return Image.open(out).convert("RGB")


def timestamps(dur: float, n: int) -> list[float]:
    """n evenly spaced times inside the clip, avoiding the first/last frame."""
    return [dur * (k + 1) / (n + 1) for k in range(n)]


def contact_sheet(clips: list[Path], out: Path, *, frames: int = 3, cols: int = 3, width: int = 320) -> Path:
    tiles: list[Image.Image] = []
    with tempfile.TemporaryDirectory() as td:
        for c in clips:
            for k, t in enumerate(timestamps(duration(c), frames)):
                im = grab(c, t, Path(td) / f"{c.stem}_{k}.png", width)
                ImageDraw.Draw(im).text((6, 4), f"{c.stem} @{t:.1f}s", fill="yellow")
                tiles.append(im)
    if not tiles:
        raise ValueError("no frames")
    tw, th = tiles[0].size
    rows = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (cols * tw, rows * th), "black")
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(out, quality=88)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="QA contact sheet")
    ap.add_argument("out", type=Path)
    ap.add_argument("clips", nargs="+", type=Path)
    ap.add_argument("--frames", type=int, default=3)
    ap.add_argument("--cols", type=int, default=3)
    a = ap.parse_args()
    print(contact_sheet(a.clips, a.out, frames=a.frames, cols=a.cols))


if __name__ == "__main__":
    main()
