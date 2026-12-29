import json
import shutil
import subprocess

import pytest

from m2a import render
from m2a.spec import Part

ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


class CountingBackend:
    name = "fake"

    def __init__(self):
        self.calls = []

    def render(self, part, dest):
        self.calls.append(part.id)
        dest.write_bytes(b"x")
        return {"render_s": 1.0, "cost_usd": 0.01}


def parts():
    return [Part(id=f"p{i}", prompt="[Shot 1] x", duration_s=2) for i in range(3)]


@pytest.fixture
def fake_video(monkeypatch):
    # CountingBackend uses nonempty bytes as stand-ins for playable clips.
    monkeypatch.setattr(render, "_valid_video", lambda path: path.stat().st_size > 0)


def test_renders_all_and_writes_ledger(tmp_path, fake_video):
    b = CountingBackend()
    rows = render.render_all(parts(), tmp_path, b)
    assert b.calls == ["p0", "p1", "p2"] and len(rows) == 3
    lines = (tmp_path / "ledger.jsonl").read_text().splitlines()
    assert [json.loads(x)["part"] for x in lines] == ["p0", "p1", "p2"]


def test_resume_skips_finished_parts(tmp_path, fake_video):
    render.render_all(parts()[:1], tmp_path, CountingBackend())
    (tmp_path / "p1.mp4").write_bytes(b"")  # empty = crashed mid-download, redo
    b = CountingBackend()
    render.render_all(parts(), tmp_path, b)
    assert b.calls == ["p1", "p2"]


@pytest.mark.parametrize("change", ["backend", "prompt", "output", "missing-ledger"])
def test_unverified_outputs_halt_before_any_submission(tmp_path, change, fake_video):
    jobs = parts()
    render.render_all(jobs[1:], tmp_path, CountingBackend())
    backend = CountingBackend()
    if change == "backend":
        backend.name = "dry-run"
    elif change == "prompt":
        jobs[1].prompt = "revised"
    elif change == "output":
        (tmp_path / "p1.mp4").write_bytes(b"other output")
    else:
        (tmp_path / "ledger.jsonl").unlink()
    with pytest.raises(ValueError, match="unverified"):
        render.render_all(jobs, tmp_path, backend)
    assert not backend.calls


def test_duplicate_names_never_submit(tmp_path):
    b = CountingBackend()
    with pytest.raises(ValueError, match="unique"):
        render.render_all(parts() * 2, tmp_path, b)
    assert not b.calls


def test_failed_render_leaves_no_output(tmp_path):
    class Boom(CountingBackend):
        def render(self, part, dest):
            dest.write_bytes(b"half")
            raise RuntimeError("node preempted")

    with pytest.raises(RuntimeError):
        render.render_all(parts(), tmp_path, Boom())
    assert not (tmp_path / "p0.mp4").exists()


@pytest.mark.parametrize("duration", ["0", "-1", "N/A"])
def test_invalid_duration_is_rejected(tmp_path, monkeypatch, duration):
    data = json.dumps({"streams": [{"index": 0}], "format": {"duration": duration}})
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, data))
    with pytest.raises(RuntimeError, match="p0.*ffprobe"):
        render.render_all(parts()[:1], tmp_path, CountingBackend())
    assert not list(tmp_path.iterdir())


@ffmpeg
def test_audio_only_render_is_discarded(tmp_path):
    class AudioOnly(CountingBackend):
        def render(self, part, dest):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=duration=1", str(dest)], check=True)
            return {"render_s": 1, "cost_usd": 0}

    with pytest.raises(RuntimeError, match="p0.*ffprobe"):
        render.render_all(parts()[:1], tmp_path, AudioOnly())
    assert not list(tmp_path.iterdir())


@ffmpeg
def test_corrupt_final_is_rendered_again(tmp_path):
    jobs = parts()[:1]
    backend = render.DryRunBackend()
    render.render_all(jobs, tmp_path, backend)
    (tmp_path / "p0.mp4").write_bytes(b"truncated")
    assert len(render.render_all(jobs, tmp_path, backend)) == 1
    assert render.render_all(jobs, tmp_path, backend) == []


@ffmpeg
def test_dry_run_makes_playable_clip(tmp_path):
    render.render_all([Part(id="d1", prompt="[Shot 1] x", duration_s=1)], tmp_path, render.DryRunBackend())
    assert (tmp_path / "d1.mp4").stat().st_size > 1000
