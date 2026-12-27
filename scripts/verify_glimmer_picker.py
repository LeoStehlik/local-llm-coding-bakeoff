"""Recompute the archived WrenLore member picker measurements using Python 3.10+."""

import csv
from collections import defaultdict
from pathlib import Path

from verify_flash_next_r2 import check, read, sha

DATA = Path(__file__).resolve().parents[1] / "results" / "glimmer-picker"


def rows(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def covered(events):
    """Union of intervals on the same client clock. Overlap counts once."""
    total = end = 0
    for start, stop in sorted((int(e["start_ms"]), int(e["end_ms"])) for e in events):
        if stop < start:
            raise ValueError("Negative duration")
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def measure(label, info):
    requests = [r for r in rows("requests") if r["run"] == label]
    tools = [t for t in rows("tools") if t["run"] == label]
    check("request sequence", [int(r["request"]) for r in requests], list(range(1, len(requests) + 1)))
    check("tool sequence", [int(t["tool_index"]) for t in tools], list(range(1, len(tools) + 1)))
    generated = sum(int(r["generated"]) for r in requests)
    auxiliary = sum(int(r["generated"]) for r in requests if r["kind"] == "aux")
    check("auxiliary tokens", auxiliary, info["aux_output"])
    check("all generated", generated, info["main_reasoning"] + info["main_other"] + auxiliary)
    read_s = sum(float(r["read_ms"]) for r in requests) / 1000
    decode_s = sum(float(r["decode_ms"]) for r in requests) / 1000
    tool_s = (covered(tools + requests) - covered(requests)) / 1000
    stalls = [t for t in tools if t["observation"] == "browser_timeout"]
    edit = min(int(t["end_ms"]) for t in tools if t["observation"] == "client")
    passed = min(int(t["end_ms"]) for t in tools if t["observation"] == "new_test_pass")
    wall = info["handover_s"]
    print(f"{label} | handover {wall}s | {generated} tokens | {generated / decode_s:.2f} tok/s")
    print(f"  First client edit {edit / 1000}s, first test pass {passed / 1000}s")
    print(f"  Read {read_s:.3f}s, decode {decode_s:.3f}s, tools outside HTTP {tool_s:.3f}s")
    print(f"  {len(stalls)} timed-out browser commands covering {covered(stalls) / 1000:.3f}s")
    return wall, generated, len(requests), len(tools), round(read_s + decode_s, 3), tool_s


def main():
    meta = read(DATA / "run.json")
    check("ticket", sha((DATA / "ticket.txt").read_bytes()), meta["ticket_sha256"])
    check("effort", (meta["effort"], meta["settings"]["chat_template_kwargs"]["enable_thinking"]),
          ("xhigh", True))
    a = measure("stock", meta["runs"]["stock"])
    b = measure("two_pass", meta["runs"]["two_pass"])
    check("stock", a, (1413, 38309, 86, 106, 1088.757, 254.483))
    check("two-pass", b, (1174, 26743, 64, 76, 1068.542, 64.901))
    print(f"Saved {a[0] - b[0]}s ({1 - b[0] / a[0]:.1%}), {a[1] - b[1]} tokens ({1 - b[1] / a[1]:.1%})")
    suites = defaultdict(dict)
    for row in rows("checks"):
        suite = suites[row["suite"]]
        if row["case"] in suite:
            raise ValueError("Duplicate case")
        suite[row["case"]] = row
    expected = {
        "numeric": (12, 12, 12, None), "visible1440": (12, 12, 12, 12),
        "visible375": (12, 12, 10, 12), "extra": (5, 5, 5, None),
        "stress": (5, 4, 3, 5), "cross": (4, 4, 4, None),
        "behavior": (12, 11, 11, None), "score": (12, 6, 11, None),
    }
    check("suite names", sorted(suites), sorted(expected))
    for name, cases in suites.items():
        scores = [len(cases)]
        for col in ("stock", "two_pass", "wrap_control"):
            values = [r[col] for r in cases.values()]
            if any(values):
                if not set(values) <= {"0", "1"}:
                    raise ValueError(f"{name} has missing or invalid values for {col}")
                scores.append(sum(map(int, values)))
            else:
                scores.append(None)
        check(name, tuple(scores), expected[name])
        print(name, "cases / stock / two-pass / separate wrap control", *scores)


if __name__ == "__main__":
    main()
