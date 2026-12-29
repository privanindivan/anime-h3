"""Pre-render checks: catch prompt mistakes before paying for GPU time.

Every rule here came from a real failed render. Rules are data
(m2a/lint_rules.json) so a new failure becomes a new rule, not a redo.

    python -m m2a.lint parts.json [--rules my_rules.json]
Exit code 1 if any ERROR.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .spec import Part, load_parts

DEFAULT_RULES = Path(__file__).with_name("lint_rules.json")
SHOT_RE = re.compile(r"\[Shot \d+\]")


@dataclass
class Finding:
    part: str
    rule: str
    level: str  # ERROR | WARN
    message: str

    def __str__(self) -> str:
        return f"{self.level:5} {self.part}  [{self.rule}] {self.message}"


def _check(rule: dict, part: Part) -> list[str]:
    """Return messages for every violation of one rule in one part."""
    kind, out = rule["type"], []
    if kind == "forbid_regex":
        for m in re.finditer(rule["pattern"], part.prompt, re.I):
            out.append(f'"{m.group(0)}": {rule["why"]}')
    elif kind == "absent_character_named":
        absent = set(part.characters) - set(part.on_screen)
        for name in absent:
            if re.search(rf"\b{re.escape(name)}\b", part.prompt, re.I):
                out.append(f'"{name}" is named but not on screen: {rule["why"]}')
    elif kind == "speaker_on_screen":
        for line in part.dialogue:
            if line.speaker not in part.on_screen and not rule.get("allow_offscreen"):
                out.append(f'speaker "{line.speaker}" not on screen: {rule["why"]}')
    elif kind == "dialogue_lang":
        for line in part.dialogue:
            if line.lang != rule["lang"]:
                out.append(f'line by {line.speaker} is "{line.lang}", expected "{rule["lang"]}"')
    elif kind == "subs_match_dialogue":
        if len(part.subs_en) != len(part.dialogue):
            out.append(f"{len(part.dialogue)} spoken lines but {len(part.subs_en)} subtitles")
    elif kind == "character_refs":
        if len(part.refs) < len(part.on_screen):
            out.append(f"{len(part.refs)} reference images for {len(part.on_screen)} on-screen characters")
    elif kind == "max_refs":
        if len(part.refs) > rule["max"]:
            out.append(f'{len(part.refs)} reference images, model accepts {rule["max"]}')
    elif kind == "seconds_per_shot":
        shots = max(1, len(SHOT_RE.findall(part.prompt)))
        per = part.duration_s / shots
        if per < rule["min"]:
            out.append(f"{shots} shots in {part.duration_s:g} s = {per:.1f} s each (min {rule['min']} s): {rule['why']}")
    elif kind == "duration_range":
        if not rule["min"] <= part.duration_s <= rule["max"]:
            out.append(f"duration {part.duration_s:g} s outside {rule['min']}-{rule['max']} s")
    else:
        raise ValueError(f"unknown rule type {kind!r}")
    return out


def lint(parts: list[Part], rules: list[dict]) -> list[Finding]:
    return [Finding(p.id, r["id"], r.get("level", "ERROR"), msg)
            for p in parts for r in rules for msg in _check(r, p)]


def load_rules(path: Path = DEFAULT_RULES) -> list[dict]:
    rules = json.loads(Path(path).read_text(encoding="utf-8"))["rules"]
    ids = [r["id"] for r in rules]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate rule id")
    return rules


def main() -> None:
    ap = argparse.ArgumentParser(description="lint part specs before rendering")
    ap.add_argument("specs", nargs="+", type=Path)
    ap.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    a = ap.parse_args()
    parts = [p for s in a.specs for p in load_parts(s)]
    findings = lint(parts, load_rules(a.rules))
    for f in findings:
        print(f)
    errors = sum(f.level == "ERROR" for f in findings)
    print(f"{len(parts)} parts, {errors} errors, {len(findings) - errors} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
