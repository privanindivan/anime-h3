import subprocess
from decimal import Decimal
from pathlib import Path
from runpy import run_path

from m2a.lint import lint, load_rules
from m2a.spec import load_parts

ROOT = Path(__file__).resolve().parents[1]


def test_only_asset_mp4s_are_unignored():
    for path, ignored in [("assets/demo.mp4", False), ("assets/other.mp4", False),
                          ("clip.mp4", True), ("renders/clip.mp4", True)]:
        result = subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT)
        assert result.returncode == (0 if ignored else 1)


def test_demo_blocks_only_the_intended_error():
    parts = load_parts(ROOT / "examples" / "blocked.json")
    assert [(f.level, f.rule) for f in lint(parts, load_rules())] == [
        ("ERROR", "absent-character")
    ]


def test_reproduce_electricity_range():
    report = run_path(str(ROOT / "benchmarks" / "reproduce.py"))["summarize"]
    lines = "\n".join(report())
    assert "109/118" in lines and "50.86 s per usable second" in lines
    assert "USD 0.0007 per usable second" in lines
    assert "USD 0.0002" in "\n".join(report(Decimal("0.05")))
    assert "USD 0.0017" in "\n".join(report(Decimal("0.35")))
    assert "Rental" not in lines
