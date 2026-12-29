"""Subtitles: build an .srt for a cut from each part's English lines.

Lines are placed inside their part's time window, spread evenly, each shown
at least `min_s` seconds when space permits, and shifted if the cut is sped up.
Real speech onsets (from a VAD or ASR pass) can be passed in to override.
"""
from __future__ import annotations


def fmt(t: float) -> str:
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(parts: list[tuple[float, list[str]]], *, speed: float = 1.0,
              min_s: float = 2.0, gap_s: float = 0.12,
              onsets: dict[int, list[float]] | None = None) -> str:
    """parts: [(duration_s, [subtitle lines]), ...] in cut order.
    onsets: optional {part_index: [start offset per line in seconds]}."""
    cues, t0 = [], 0.0
    for i, (dur, lines) in enumerate(parts):
        dur_out = dur / speed
        if lines:
            starts = []
            for offset in (onsets or {}).get(i, [])[:len(lines)]:
                if not 0 <= offset < dur or (starts and offset <= starts[-1]):
                    break
                starts.append(offset)
            # Spread missing cues over the time left after the last usable onset.
            if not starts:
                starts.append(0.0)
            last = starts[-1]
            slots = len(lines) - len(starts) + 1
            starts.extend(last + (dur - last) * k / slots for k in range(1, slots))
            starts = [s / speed for s in starts]
            for k, (line, s) in enumerate(zip(lines, starts)):
                nxt = starts[k + 1] if k + 1 < len(lines) else dur_out
                end = min(nxt, max(s + min_s, nxt - gap_s))
                cues.append((t0 + s, t0 + end, line))
        t0 += dur_out
    return "".join(f"{n}\n{fmt(a)} --> {fmt(b)}\n{text}\n\n" for n, (a, b, text) in enumerate(cues, 1))
