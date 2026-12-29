"""Part spec: one JSON object per ~10 s shot.

{
  "id": "ep01_p003",
  "duration_s": 10,
  "characters": {"kai": "tall man, short black hair, grey hooded coat"},
  "on_screen": ["kai"],
  "refs": ["refs/kai_sheet.png", "refs/station_plate.png"],
  "prompt": "[Shot 1] ... [Shot 2] ...",
  "dialogue": [{"speaker": "kai", "lang": "ja", "text": "..."}],
  "subs_en": ["..."]
}
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Line:
    speaker: str
    text: str
    lang: str = "ja"


@dataclass
class Part:
    id: str
    prompt: str
    duration_s: float = 10.0
    characters: dict[str, str] = field(default_factory=dict)
    on_screen: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    dialogue: list[Line] = field(default_factory=list)
    subs_en: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Part":
        d = dict(d)
        d["dialogue"] = [Line(**x) for x in d.get("dialogue", [])]
        known = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in known})


def load_parts(path: Path) -> list[Part]:
    """A file holds one part object or a list of them."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Part.from_dict(x) for x in (data if isinstance(data, list) else [data])]
