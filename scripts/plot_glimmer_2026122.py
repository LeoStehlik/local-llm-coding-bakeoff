"""Draw the handover and generated-token comparison with the Python standard library."""

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/figures/glimmer-2026122.svg"
VERSIONS = ("2026.12.1", "2026.12.2")
TICKETS = {"upsert": "Bulk upserts", "checks": "CHECK constraints",
           "review": "Blind PR review", "picker": "Member picker"}


def elapsed(seconds):
    m, s = divmod(round(seconds), 60)
    return f"{m}m {s:02d}s"


def render(results):
    ink, soft, rule = "#152e3b", "#435d6b", "#d9e3e7"
    colors = ("#567087", "#007366")
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="624" viewBox="0 0 1140 624" '
        'role="img" aria-labelledby="name description">',
        '<title id="name">Glimmer two-pass on four OpenCode tasks</title>',
        '<desc id="description">One attempt per build per task. The first bar is the previous version, '
        'the second is the ordered text worker. The time and token axes start at zero.</desc>',
        '<g font-family="DejaVu Sans, Arial, sans-serif">',
    ]

    def text(x, y, string, size, color=ink, bold=False, anchor="start"):
        weight = "bold" if bold else "normal"
        out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-weight="{weight}" '
                   f'font-size="{size}" fill="{color}">{escape(string)}</text>')

    def rect(x, y, w, h, color):
        out.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')

    rect(0, 0, 1140, 700, "#ffffff")
    text(32, 39, "SKEPTIKAL STRATA    /    MUSE GLIMMER 1.5    /    STRIX HALO", 16, colors[1], True)
    text(32, 87, "Four independent tickets, same two-pass adapter", 37, ink, True)
    for i, label in enumerate(("2026.12.1  Automatic", "2026.12.2  Ordered")):
        x = 33 + 285 * i
        rect(x, 109, 21, 14, colors[i])
        text(x + 31, 123, label, 18, colors[i], True)
    text(1105, 123, "xhigh on both builds", 18, soft, False, "end")
    text(32, 178, "OpenCode ticket", 18, soft, True)
    for x, label in ((275, "Time to handover"), (710, "Generated tokens")):
        text(x, 178, label, 19, ink, True)
    scales = [max(results[t][v]["wall_s"] for t in TICKETS for v in VERSIONS),
              max(results[t][v]["all"]["generated"] for t in TICKETS for v in VERSIONS)]
    for j, (task, label) in enumerate(TICKETS.items()):
        y = 196 + j * 87
        rect(32, y, 1074, 1, rule)
        text(32, y + 49, label, 19, ink, True)
        for i, version in enumerate(VERSIONS):
            row = results[task][version]
            for k, (number, x) in enumerate(((row["wall_s"], 275), (row["all"]["generated"], 710))):
                rect(x, y + 20 + 30 * i, 280 * number / scales[k], 16, colors[i])
                value = elapsed(number) if k == 0 else f"{number:,}"
                text(x + 387, y + 35 + 30 * i, value, 19, colors[i], True, "end")
    rect(32, 544, 1074, 2, ink)
    text(32, 577, "One attempt per version per ticket. Each clock starts at launch. Tokens include auxiliary requests.", 17, soft)
    text(32, 605, "AMD Ryzen AI Max+ 395   /   128 GB   /   Native W4A8   /   DFlash-2", 16, soft)
    return "\n".join(out + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    data = json.loads((ROOT / "results/glimmer-2026.12.2/runs.json").read_bytes())
    OUT.write_text(render(data["results"]), encoding="utf-8")
