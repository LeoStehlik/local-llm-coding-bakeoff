"""Write the original vector figure to stdout from public counters."""

import json
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "results/qwen4-t2-2026-12-29/low"
replies = [
    row["ids"]
    for row in json.loads((root / "repeats.json").read_text())["sqlite-two-low"]
    if row["ids"]["tandem"]
]
calls = [
    row
    for row in map(json.loads, (root / "requests.jsonl").read_text().splitlines())
    if row["n"] > 1
]
total = sum(seg["output"] for row in calls for seg in row["segments"])
repeats = sum(r["tandem"]["matched"] for r in replies)
if len(replies) != 2 or not (total > repeats > 0):
    raise ValueError("unexpected records")

ink = "#122640"
muted = "#445976"
grey = "#c5d3e2"
blue = "#125f9b"
red = "#bd422a"
print(
    '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="492" viewBox="0 0 1000 492" role="img" aria-labelledby="title description">'
)
print('<title id="title">Qwen4 two-pass on one SQLite task, low reasoning</title>')
print(
    '<desc id="description">After each original passage, the two runs of exact copies occupied '
    + str(repeats)
    + " positions. Horizontal distances share the same token scale. The last bar segment is a partial copy.</desc>"
)
print('<rect width="1000" height="492" fill="#f7fafc" rx="14"/>')


def text(x, y, value, size=18, color=ink, weight=400, align="start"):
    print(
        f'<text font-family="Liberation Sans, Arial, sans-serif" x="{x}" y="{y}" text-anchor="{align}" font-weight="{weight}" font-size="{size}" fill="{color}">{escape(value)}</text>'
    )


def rect(x, y, w, h, c):
    if w > 0:
        print(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{c}"/>')


text(42, 43, "SKEPTIKAL STRATA    /    QWEN4 TWO-PASS    /    SQLITE    /    LOW", 16, muted, 700)
text(42, 94, f"{100 * repeats / total:.1f}% of worker output went into exact copies", 36, ink, 700)
text(
    42,
    130,
    f"{repeats:,} repeated positions across {total:,} generated tokens. No source edit in 25 minutes.",
    21,
    muted,
)
for x, c, s in [
    (42, grey, "Lead-in or tail"),
    (274, blue, "First occurrence"),
    (532, red, "Consecutive copies"),
]:
    rect(x, 160, 20, 16, c)
    text(x + 30, 175, s, 18, ink)
scale = 916 / max(r["count"] for r in replies)
for i, r in enumerate(replies):
    t = r["tandem"]
    y = 239 + i * 104
    text(
        42,
        y - 13,
        f"Request {11 + 2 * i}    /    {t['period']:,} tokens × {t['whole']} full occurrences",
        20,
        ink,
        700,
    )
    text(958, y - 13, f"{t['matched']:,} repeated positions", 19, red, 700, "end")
    rect(42, y, r["count"] * scale, 45, grey)
    if t["span"] != t["matched"] + t["period"] or t["offset"] + t["span"] > r["count"]:
        raise ValueError("broken span")
    for j in range(0, t["span"], t["period"]):
        start = t["offset"] + j
        width = min(t["span"] - j, t["period"])
        rect(42 + start * scale, y, width * scale - 2, 45, blue if j == 0 else red)
text(
    42,
    435,
    "Each bar shows one saved reasoning segment on the same token scale. Final partial copies count.",
    18,
    muted,
)
text(
    42,
    464,
    "The percentage uses all worker output for the task, excluding the automatic title.",
    18,
    muted,
)
print("</svg>")
