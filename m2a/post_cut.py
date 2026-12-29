"""Join scene MP4s at 24 fps, match audio to video, and subtitle timed H3 dialogue."""

import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

DIALOGUE = re.compile(
    r"At (\d+):([0-5]\d)\.(\d{3}),?\s+(?:<Subject \d+>\s*)?"
    r"(?:(?!At \d+:|[<\n]).){0,160}?<d>\[[^\]]+\]\s*([^<]+)</d>", re.I)
FPS = 24


def srt_time(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def subtitles(prompt, translations, offset, duration, factor):
    """Map script seconds to delivery time, leaving a gap between adjacent lines."""
    lines = sorted(((int(m)*60 + int(s) + int(ms)/1000) * factor, line.strip())
                   for m, s, ms, line in DIALOGUE.findall(prompt))
    for i, (start, line) in enumerate(lines):
        end = min(duration, start + 2.6 * factor)
        if i + 1 < len(lines):
            end = min(end, lines[i+1][0] - 0.12 * factor)
        if end > start and line:
            yield (srt_time(offset + start), srt_time(offset + end), translations.get(line) or line)


def probe(path):
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "stream=codec_type,duration", "-of", "json", path])
    streams = json.loads(raw)["streams"]
    for stream in streams:
        if stream["codec_type"] == "video" and "duration" in stream:
            return float(stream["duration"]), any(s["codec_type"] == "audio" for s in streams)
    raise ValueError(f"Missing video duration in {path}")


def finish(args, temp):
    translations = json.loads(args.tr.read_text(encoding="utf-8-sig")) if args.tr else {}
    if not isinstance(translations, dict):
        raise ValueError("Translations must be a JSON object")
    speeds = {}
    for item in args.scene_speed:
        name, value = item.split("=", 1)
        if name not in args.order or not 0.5 <= float(value) <= 2:
            raise ValueError("Use a listed scene and a speed between 0.5 and 2")
        speeds[name] = float(value)

    command = ["ffmpeg", "-v", "error", "-y"]
    graph, pairs, cues = [], [], []
    elapsed = 0
    for i, name in enumerate(args.order):
        if not re.fullmatch(r"[\w-]+", name):
            raise ValueError(f"Invalid scene ID {name}")
        path = (args.scenes / f"{name}.mp4").resolve()
        if path == args.out:
            raise ValueError("Output would replace an input scene")
        native, audio = probe(path)
        command.extend(["-i", path])
        local = speeds.get(name, 1)
        rate = local * args.speed
        frames = max(1, round(native * FPS / rate))
        length = frames / FPS
        if args.prompts:
            prompt = (args.prompts / f"{name}.txt").read_text(encoding="utf-8-sig")
            cues.extend(subtitles(prompt, translations, elapsed / FPS, length, args.gen_speed / rate))
        elapsed += frames

        # Quantize each scene once. Trim decoded audio to that same frame boundary
        # so AAC padding cannot accumulate across cuts.
        width, height = args.width, args.height
        video = (f"[{i}:v:0]settb=AVTB,setpts=(PTS-STARTPTS)/{rate},fps={FPS},"
                 f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=decrease,"
                 f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
                 f"tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames}")
        sound = (f"[{i}:a:0]asetpts=PTS-STARTPTS,aresample=48000,"
                 f"aformat=channel_layouts=stereo" if audio else "anullsrc=r=48000:cl=stereo")
        if audio:
            for speed in (local, args.speed):
                if speed != 1:
                    sound += f",atempo={speed}"
        sound += f",apad,atrim=end_sample={frames * (48000 // FPS)}"
        fade = min(args.fade_ms / 1000, length / 2)
        if fade:
            sound += f",afade=t=in:d={fade},afade=t=out:st={length-fade}:d={fade}"
        if i == len(args.order)-1 and args.end_fade:
            tail = min(args.end_fade, length)
            fade_out = f"fade=t=out:st={length-tail}:d={tail}"
            video += "," + fade_out
            sound += ",a" + fade_out
        graph.extend([video + f"[v{i}]", sound + f"[a{i}]"])
        pairs.append(f"[v{i}][a{i}]")

    graph.append("".join(pairs) + f"concat=n={len(pairs)}:v=1:a=1[cut][audio]")
    filters = "[cut]unsharp=5:5:0.4:5:5:0"
    srt = "".join(f"{i}\n{a} --> {b}\n{line}\n\n" for i, (a, b, line) in enumerate(cues, 1))
    if cues and not args.no_subs:
        # A simple relative name avoids filter escaping on every platform.
        (temp / "captions.srt").write_text(srt, encoding="utf-8")
        filters += f",subtitles=captions.srt:force_style='FontSize={args.font_size},Outline=1.5'"
    graph.append(filters + "[video]")
    subprocess.run(command + ["-filter_complex", ";".join(graph), "-map", "[video]", "-map", "[audio]",
                              "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
                              "-movflags", "+faststart", args.out], cwd=temp, check=True)
    if args.prompts:
        args.out.with_suffix(".srt").write_text(srt, encoding="utf-8")
    print(f"{args.out}  {elapsed/FPS:.3f}s  {len(cues)} cues")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", required=True, type=Path, help="directory of ID.mp4 files")
    parser.add_argument("--order", nargs="+", required=True, help="scene IDs in playback order")
    parser.add_argument("--out", required=True, type=Path, help="destination MP4")
    parser.add_argument("--prompts", type=Path, help="directory of ID.txt prompts for SRT generation")
    parser.add_argument("--tr", type=Path, help="JSON mapping spoken lines to subtitles")
    parser.add_argument("--no-subs", action="store_true", help="keep SRT separate instead of burning it in")
    parser.add_argument("--font-size", type=int, default=15, help="subtitle size on a 288-line canvas")
    parser.add_argument("--width", type=int, default=1920, help="even output width (1920)")
    parser.add_argument("--height", type=int, default=1080, help="even output height (1080)")
    parser.add_argument("--speed", type=float, default=1, help="playback multiplier (0.5 to 2)")
    parser.add_argument("--scene-speed", nargs="+", default=[], metavar="ID=FACTOR",
                        help="additional playback multipliers (0.5 to 2)")
    parser.add_argument("--gen-speed", type=float, default=1, help="native seconds per script second for cues")
    parser.add_argument("--fade-ms", type=int, default=80, help="audio fade at each edge in milliseconds")
    parser.add_argument("--end-fade", type=float, default=0.8, help="final fade to black in seconds")
    args = parser.parse_args()
    if any(n < 2 or n % 2 for n in (args.width, args.height)) or args.font_size < 1:
        parser.error("Use positive even dimensions and a positive font size")
    if not 0.5 <= args.speed <= 2 or not 0 < args.gen_speed < math.inf:
        parser.error("Invalid playback or cue multiplier")
    if args.fade_ms < 0 or not 0 <= args.end_fade < math.inf:
        parser.error("Fade lengths must be finite and nonnegative")
    if args.out.suffix.lower() != ".mp4" or (args.tr and not args.prompts):
        parser.error("Use an MP4 destination and supply --prompts with --tr")
    try:
        args.out = args.out.resolve()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            finish(args, Path(tmp))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
