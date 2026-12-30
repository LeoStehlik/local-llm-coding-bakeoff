"""Plot the four original OpenCode runs from local receipts. No chart library needed."""

import argparse
import json
from datetime import datetime
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLUE = "#384eab"
ORANGE = "#b44217"
INK = "#122940"
MUTED = "#415c72"
TEAL = "#00755a"
ROWS = (
    ("stock-mtp", "Stock + MTP"),
    ("25", "Update 25"),
    ("100", "Update 100"),
    ("900", "Update 900"),
)
LEFT = 236
RIGHT = 1046
WIDTH = 1212
HEIGHT = 732


def stamp(seconds):
    m, s = divmod(round(seconds), 60)
    return f"{m}:{s:02d}"


def axis(seconds):
    if not 0 <= seconds <= 1500:
        raise ValueError(f"{seconds} outside the chart")
    return LEFT + seconds * (RIGHT - LEFT) / 1500


def draw():
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">',
        '<title id="title">When did Qwen4 change the code?</title>',
        '<desc id="description">Stock first changed the code at 16 minutes and 5 seconds and reached 19 of 20 checks. Three original two-pass checkpoints left the checkout unchanged. The last 35 tool calls at update 900 alternated between two reads.</desc>',
    ]

    def box(x, y, w, h, fill):
        out.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{fill}"/>'
        )

    def label(x, y, s, size=17, fill=INK, bold=False, anchor="start"):
        weight = 700 if bold else 400
        out.append(
            f'<text x="{x:.2f}" y="{y:.2f}" font-family="DejaVu Sans, Arial, sans-serif" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'
        )

    def diamond(x, y):
        out.append(
            f'<path d="M {x:.2f} {y - 11} l 11 11 -11 11 -11 -11 Z" fill="{TEAL}" stroke="white" stroke-width="2"/>'
        )

    box(0, 0, WIDTH, HEIGHT, "#f8fafc")
    box(0, 0, WIDTH, 7, BLUE)
    label(35, 47, "SKEPTIKAL TECHIE    /    LOCAL LLM CODING BAKE-OFF", 15, BLUE, True)
    label(WIDTH - 35, 47, "30 DEC 2026", 15, MUTED, True, "end")
    label(33, 95, "When did Qwen4 change the code?", 38, INK, True)
    label(
        35,
        130,
        "One SQLite ticket. Four fresh checkouts. Same 25 minutes, same low reasoning setting.",
        19,
        MUTED,
    )
    box(37, 156, 3, 21, BLUE)
    label(52, 173, "New tool input", 16)
    box(225, 152, 3, 29, ORANGE)
    label(240, 173, "Repeated tool input", 16)
    diamond(465, 166)
    label(483, 173, "First source change seen on disk", 16)
    label(WIDTH - 35, 173, "OpenCode 2.6.7  /  Strix Halo", 16, MUTED, False, "end")
    label(35, 221, "PROFILE", 14, MUTED, True)
    label(WIDTH - 35, 221, "TESTS", 14, MUTED, True, "end")
    for minute in range(0, 26, 5):
        x = axis(minute * 60)
        box(x - 0.7, 232, 1.4, 383, "#d4dfe8")
        label(x, 221, str(minute) + " min", 15, MUTED, True, "middle")

    for i, (key, name) in enumerate(ROWS):
        r = json.loads((HERE / "measurements" / (key + ".json")).read_text())
        profile = "Single pass" if i == 0 else "Two passes"
        start = datetime.fromisoformat(r["run"]["start_utc"])
        launch = datetime.fromisoformat(r["run"]["launch_utc"])
        offset = (start - launch).total_seconds()
        if r["run"]["rc"] != 124 or r["run"]["limit_s"] != 1500:
            raise ValueError("Check timeouts")
        y = 267 + 98 * i
        label(35, y + 4, name, 22, INK, True)
        label(35, y + 29, profile, 16, MUTED)
        g = r["grade"]["acceptance"]
        label(
            WIDTH - 35,
            y + 6,
            f"{g['passed']}/{g['total']}",
            23,
            TEAL if g["passed"] else INK,
            True,
            "end",
        )
        box(LEFT, y - 1, RIGHT - LEFT, 2, "#a5b8c6")
        labels = r["first_occurrences"]["argument"]
        events = r["tools"]
        for n, (tool, first) in enumerate(zip(events, labels, strict=True), 1):
            t = axis(offset + tool["at_s"])
            height = 36 if first < n else 22
            box(t - 1.6, y - height / 2, 3.2, height, ORANGE if first < n else BLUE)
        edit = r["first_snapshot_s"]
        if edit is not None:
            x = axis(edit)
            diamond(x, y)
            label(x, y - 21, stamp(edit), 16, TEAL, True, "middle")
        copies = [s["tandem"] for s in r["segments"] if s["tandem"]]
        info = f"{len(events)} calls, {len(set(labels))} distinct inputs"
        if copies:
            q = max(copies, key=lambda t: t["span"])
            info += f"    /    {q['whole']} copies of a {q['period']:,}-token passage"
        elif edit is not None:
            info += "    /    Test file added"
        else:
            info += "    /    No source change"
        label(LEFT, y + 42, info, 16, INK)
    box(35, 633, WIDTH - 70, 1.5, "#ccd9e3")
    label(
        35,
        666,
        "Update 900 spent its last 35 calls alternating between two reads. The results never changed.",
        18,
        INK,
        True,
    )
    label(
        35,
        699,
        "Ticks show tool events. Calls close together can overlap. Tests grade the source left when time ran out.",
        16,
        MUTED,
    )
    return "\n".join([*out, "</svg>", ""])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    file = HERE / "timeline.svg"
    if cli.parse_args().check:
        if file.read_text() != draw():
            raise SystemExit("Chart and receipts differ")
        print("Chart matches the original four attempts.")
    else:
        file.write_text(draw())
