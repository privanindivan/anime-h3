"""Split a constant-frame-rate render near scripted boundaries and make a review sheet."""

import argparse
import io
import json
import math
import subprocess
from fractions import Fraction
from itertools import accumulate
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def frame_changes(source):
    """Stream small gray frames, keeping one score per incoming frame."""
    command = ["ffmpeg", "-v", "error", "-i", source, "-map", "0:v:0",
               "-vf", "scale=160:90,format=gray", "-fps_mode", "passthrough",
               "-f", "rawvideo", "-"]
    scores = []
    previous = None
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        while raw := process.stdout.read(160 * 90):
            current = np.frombuffer(raw, np.uint8).astype(np.int16)
            scores.append(0 if previous is None else float(np.abs(current - previous).mean()))
            previous = current
    if process.returncode or not scores:
        raise ValueError("Could not decode video frames")
    return scores


def find_cuts(scores, durations, window):
    """Scale the script to the render. Divide overlapping searches at their midpoint."""
    count = len(scores)
    expected = [round(t * count / sum(durations)) for t in accumulate(durations)]
    if any(a >= b for a, b in zip([0] + expected, expected)):
        raise ValueError("Scene too short to contain a frame")
    cuts = []
    for i, center in enumerate(expected[:-1]):
        left = (expected[i-1] + center) // 2 + 1 if i else 1
        right = (center + expected[i+1]) // 2
        candidates = range(max(left, center-window), min(right, center+window) + 1)
        cuts.append(max(candidates, key=lambda k: (scores[k], -abs(k-center))))
    return cuts


def split(args):
    source = args.source.resolve()
    rate = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=avg_frame_rate", "-of", "csv=p=0", source], text=True)
    fps = float(Fraction(rate.strip()))
    scores = frame_changes(source)
    cuts = find_cuts(scores, args.durations, round(args.window * fps))
    edges = [0, *cuts, len(scores)]
    folder = args.out / "scenes"
    folder.mkdir(parents=True, exist_ok=True)
    bounds = {}
    sheet = Image.new("RGB", (320 * args.per, 180 * len(args.durations)))
    draw = ImageDraw.Draw(sheet)
    for row, (first, last) in enumerate(zip(edges, edges[1:])):
        name = f"S{row+1}"
        target = folder / f"{name}.mp4"
        if target.resolve() == source:
            raise ValueError("Choose an output directory separate from the source")
        start, end = first / fps, last / fps
        bounds[name] = [start, end]
        print(f"{name}  {start:.3f} to {end:.3f} s")
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-i", source, "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", f"trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS",
            "-af", f"atrim=start={start}:end={end},asetpts=PTS-STARTPTS",
            "-c:v", "libx264", "-crf", "16", "-c:a", "aac", target], check=True)
        for col in range(args.per):
            frame = first + int((col + 0.5) * (last-first) / args.per)
            png = subprocess.check_output([
                "ffmpeg", "-v", "error", "-ss", f"{frame/fps:.8f}", "-i", source,
                "-frames:v", "1", "-vf", "scale=320:180:force_original_aspect_ratio=decrease,"
                "pad=320:180:(ow-iw)/2:(oh-ih)/2", "-f", "image2pipe", "-c:v", "png", "-"])
            x, y = col * 320, row * 180
            sheet.paste(Image.open(io.BytesIO(png)), (x, y))
            draw.text((x+5, y+5), f"{name}  {frame/fps:.2f}s", fill="yellow", stroke_width=2,
                      stroke_fill="black")
    (args.out / "scene_bounds.json").write_text(json.dumps(bounds, indent=2), encoding="utf-8")
    sheet.save(args.out / "sheet.jpg", quality=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="one rendered chain with optional audio")
    parser.add_argument("--durations", nargs="+", type=float, required=True,
                        help="planned seconds per scene, in order")
    parser.add_argument("--out", type=Path, required=True, help="folder for clips, JSON and sheet.jpg")
    parser.add_argument("--window", type=float, default=0.5, help="search radius in seconds (default 0.5, 0 for exact splits)")
    parser.add_argument("--per", type=int, default=3, help="review frames per scene (default 3)")
    args = parser.parse_args()
    if not all(math.isfinite(d) and d > 0 for d in args.durations) or args.per < 1:
        parser.error("durations and sample count must be positive")
    if not math.isfinite(args.window) or args.window < 0:
        parser.error("window must be finite and nonnegative")
    try:
        split(args)
    except (ValueError, OSError, subprocess.CalledProcessError, ZeroDivisionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
