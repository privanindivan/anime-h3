"""Render parts on a GPU backend, resume-safe.

Backends
- dry-run: makes a placeholder clip per part with ffmpeg (no GPU, no account).
           Use it to test the whole pipeline end to end for free.
- comfy:   sends each part straight to a ComfyUI server (rented GPU or local)
           running MiniMax H3 models. See worker/ and README.md.
           Your container (not included) reads job["input"], renders with H3
           and returns {"video_url": ...} as the job output.

Resume checks the ledger, backend, spec and output bytes. Use a separate
directory for each variant. Reconcile remote jobs after a timeout.

    python -m m2a.render parts.json out/ --backend dry-run
    python -m m2a.render parts.json out/ --backend comfy --url http://HOST:8188
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict
from pathlib import Path

from .lint import lint, load_rules
from .spec import Part, load_parts



class DryRunBackend:
    name = "dry-run"

    def render(self, part: Part, dest: Path) -> dict:
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc2=size=960x544:rate=24:duration={part.duration_s}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={part.duration_s}",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dest),
        ]
        t0 = time.time()
        subprocess.run(cmd, check=True)
        return {"render_s": round(time.time() - t0, 2), "cost_usd": 0.0}



def make_backend(name: str, url: str = "", base_dir: Path = Path(".")):
    if name == "dry-run":
        return DryRunBackend()
    if name == "comfy":
        from .comfy import ComfyBackend
        url = url or os.environ.get("COMFY_URL", "")
        if not url:
            sys.exit("comfy backend needs --url http://HOST:8188 (or COMFY_URL in .env)")
        return ComfyBackend(url, usd_per_hour=float(os.environ.get("GPU_USD_PER_HOUR", "0")),
                            base_dir=base_dir)
    sys.exit(f"unknown backend: {name}")


def load_env(path: Path = Path(".env")) -> None:
    """Minimal .env reader (KEY=VALUE lines); real environment wins."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _valid_video(path: Path) -> bool:
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=index:format=duration", "-of", "json", str(path)],
                           capture_output=True)
    if probe.returncode:
        return False
    try:
        info = json.loads(probe.stdout)
        return bool(info["streams"]) and float(info["format"]["duration"]) > 0
    except (KeyError, TypeError, ValueError):
        return False


def _fingerprint(part: Part, backend) -> str:
    inputs = {"part": asdict(part), "backend": backend.name}
    if backend.name == "comfy" and hasattr(backend, "base_dir"):
        inputs["refs"] = [_digest(backend.base_dir / ref) for ref in part.refs]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def render_all(parts: list[Part], out_dir: Path, backend, ledger_name: str = "ledger.jsonl") -> list[dict]:
    """Validate the entire local batch before making the first paid request."""
    ids = [p.id.casefold() for p in parts]
    if len(ids) != len(set(ids)) or any(
        not re.fullmatch(r"[a-z0-9_-][a-z0-9_.-]*", name) or name.endswith((".", ".part"))
        for name in ids
    ):
        raise ValueError("Use unique file-safe part IDs without the .part suffix")
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = out_dir / ledger_name
    previous = {}
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                previous[row["part"]] = row
    pending = []
    for part in parts:
        dest = out_dir / f"{part.id}.mp4"
        fingerprint = _fingerprint(part, backend)
        if dest.is_file() and _valid_video(dest):
            last = previous.get(part.id, {})
            if (last.get("backend") != backend.name or last.get("input_sha256") != fingerprint
                    or last.get("output_sha256") != _digest(dest)):
                raise ValueError(f"{part.id}: unverified existing output. Use a new output directory.")
            print(f"skip  {part.id} (already rendered)")
            continue
        pending.append((part, dest, fingerprint))
    done = []
    for part, dest, fingerprint in pending:
        tmp = dest.with_suffix(".part.mp4")
        info = backend.render(part, tmp)
        if not tmp.is_file() or not _valid_video(tmp):
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"{part.id}: invalid output, ffprobe requires a video stream and positive duration")
        tmp.replace(dest)  # only a complete file counts as done
        row = {"part": part.id, "backend": backend.name, "duration_s": part.duration_s,
               **info, "input_sha256": fingerprint, "output_sha256": _digest(dest)}
        with ledger.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        done.append(row)
        print(f"done  {part.id}  {info['render_s']} s  ${info['cost_usd']}")
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("parts", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--backend", default="dry-run", choices=["dry-run", "comfy"])
    ap.add_argument("--url", default="", help="ComfyUI server for --backend comfy")
    ap.add_argument("--rules", type=Path, default=Path(__file__).with_name("lint_rules.json"))
    ap.add_argument("--skip-lint", action="store_true", help="not recommended: lint is free, GPUs are not")
    a = ap.parse_args(argv)

    load_env()
    parts = load_parts(a.parts)
    if not a.skip_lint:
        errors = [f for f in lint(parts, load_rules(a.rules)) if f.level == "ERROR"]
        if errors:
            for f in errors:
                print(f)
            print(f"refusing to render: {len(errors)} lint error(s)")
            return 1
    rows = render_all(parts, a.out, make_backend(a.backend, a.url, a.parts.parent))
    total = sum(r["cost_usd"] for r in rows)
    print(f"rendered {len(rows)} part(s), cost ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
