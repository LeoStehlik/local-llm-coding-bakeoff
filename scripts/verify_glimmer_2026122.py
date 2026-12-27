"""Verify each OpenCode ticket against its own earlier attempt and recorded counters.

Run in Python 3.10+ without network access or model weights. Each comparison
describes one historical attempt per build on that ticket.
"""

import csv
import math
from pathlib import Path

from verify_flash_next_r2 import check, read, sha

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results/glimmer-2026.12.2"
PREV = ROOT / "results/glimmer-t2"
PICKER = ROOT / "results/glimmer-picker"
OLD, NEW = "2026.12.1", "2026.12.2"
TASKS = ("upsert", "checks", "review", "picker")
COUNTS = ("fresh", "cached", "generated", "reasoning")
MODEL = "1e30a760d3b4937a623d75713c6cdb13f6b8e2b89d411e03d21c69abf12ea411"
WORKERS = {
    OLD: "8e56e600fb9538fca57d3cab511cad6174bb6e9418b0931d560684ddcb65235b",
    NEW: "708bf05c367f853c2fd0ea18d0160478730959157e76843e1afed35922ecfed5",
}


def csv_rows(name, folder=DATA):
    with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def counters(rows):
    totals = {k: sum(int(r[k]) for r in rows) for k in COUNTS}
    totals["calls"] = len(rows)
    for output, key in (("read_s", "prefill_ms"), ("decode_s", "decode_ms")):
        values = [float(r[key]) for r in rows]
        if not values or not all(math.isfinite(x) and x >= 0 for x in values):
            raise ValueError(f"{key} timing missing or outside its range")
        totals[output] = round(math.fsum(values) / 1000, 4)
    return totals


def match_steps(data, steps, result):
    check("request sequence", [int(r["request"]) for r in data], list(range(1, len(data) + 1)))
    main = sorted((r for r in data if int(r["main_step"])), key=lambda r: int(r["main_step"]))
    check("main steps", len(main), len(steps))
    for ix, (r, s) in enumerate(zip(main, steps), 1):
        check("unique step", (int(r["main_step"]), int(s["step"])), (ix, ix))
        check("client and server token counts", [s[k] for k in COUNTS], [r[k] for k in COUNTS])
    for r in data:
        if min(int(r[k]) for k in COUNTS) < 0 or int(r["generated"]) < int(r["reasoning"]):
            raise ValueError("invalid token counts")
        if not 0 <= int(r["accepted"]) <= int(r["drafted"]):
            raise ValueError("invalid draft counts")
    if result["first_code_s"] is not None and not 0 <= result["first_code_s"] <= result["wall_s"]:
        raise ValueError("first edit outside the ticket clock")
    check("main agent", counters(main), result["main"])
    check("all finished requests", counters(data), result["all"])
    if not 0 < result["wall_s"] <= 3600:
        raise ValueError("elapsed time outside the ticket budget")


def check_inputs(doc):
    check("Glimmer T2 worker binaries", doc["worker_sha256"], WORKERS)
    check("original adapter", doc["adapter_sha256"], MODEL)
    check("effort and context", (doc["effort"], doc["context"], doc["chunk"]), ("xhigh", 131072, 2048))
    check("profile", (doc["precision"], doc["cache_mib"], doc["draft"]), ("native", 4096, "INT4-assistant"))
    fixture = read(PICKER / "run.json")
    check("sampling", doc["sampler"], {k: v for k, v in fixture["settings"].items() if k != "chat_template_kwargs"})
    pins = read(PREV / "inputs.json")
    check("pinned task set", set(doc["inputs"]), set(TASKS))
    check("reference settings", doc["sampler"], {k: v for k, v in pins["t2_main_parameters"].items()
                                                 if k != "max_tokens"})
    for task in TASKS:
        info = doc["inputs"][task]
        check("OpenCode", info["opencode_version"], "2.6.7" if task == "picker" else "2.3.2")
        if task == "picker":
            check("picker pins", info, {k: fixture[k] for k in info})
            check("picker ticket", sha((PICKER / "ticket.txt").read_bytes()), info["ticket_sha256"])
        else:
            check("same checkout, prompt and client", info, pins["tickets"][task])
            folder = ROOT / "tasks" / ("pr189-review" if task == "review" else task)
            prompt = (folder / "prompt.txt").read_bytes()
            if task == "review":
                check("review commands", sha((folder / "review-tests").read_bytes()), info["helper_sha256"])
            else:
                prompt = prompt.decode().strip().encode()
            check("task digest", sha(prompt), info["prompt_sha256"])


def check_old(task, data, result):
    if task == "picker":
        old = read(PICKER / "run.json")["runs"]["two_pass"]
        check("prior picker worker and adapter", (old["worker_sha256"], old["adapter_sha256"]), (WORKERS[OLD], MODEL))
        check("prior picker reasoning", result["main"]["reasoning"], old["main_reasoning"])
        check("picker handover", result["wall_s"], old["handover_s"])
        check("picker diff", result["patch_sha256"], old["submission_sha256"])
        archived = [r for r in csv_rows("requests", PICKER) if r["run"] == "two_pass"]
        fields = ("fresh", "reused", "generated", "read_ms", "decode_ms")
    else:
        old = read(PREV / "scorecard.json")["T2"][task]
        check("prior worker and adapter", (old["worker"], old["adapter"]), (WORKERS[OLD], MODEL))
        check("prior session", [result[k] for k in ("started", "first_code_s", "tools", "compactions")],
              [old[k] for k in ("start", "first", "tools", "compactions")])
        check("previous handover", result["wall_s"], old["wall"])
        check("previous scores", result["review" if task == "review" else "score"], old["score"])
        archived = [r for r in csv_rows("t2-service", PREV) if r["task"] == task]
        fields = ("fresh", "cached", "generated", "prefill_ms", "decode_ms")
    check("previous requests", len(data), len(archived))
    for r, a in zip(data, archived):
        check("same prior run", [float(r[k]) for k in ("fresh", "cached", "generated", "prefill_ms", "decode_ms")],
              [float(a[k]) for k in fields])


def check_sqlite(doc):
    case = doc["results"]
    for task in ("upsert", "checks"):
        for version, path in [(OLD, f"glimmer-t2/T2-{task}.patch"), (NEW, f"glimmer-2026.12.2/{task}.patch")]:
            result = case[task][version]
            check("submission digest", sha((ROOT / "patches" / path).read_bytes()), result["patch_sha256"])
            for name, score in result["score"].items():
                check(name, score["passed"] + score["skipped"] + len(score["failed"]) + len(score["errors"]),
                      score["total"])
            failed = [] if task == "upsert" else ["test_reorder_rename_and_remove_comments"]
            if task == "checks" and version == OLD:
                failed.insert(0, "test_line_comment_newline_and_enforcement")
            check("acceptance failures", result["score"]["acceptance"]["failed"], failed)
    check("new CHECK tests", case["checks"][NEW]["authored"],
          {k: {"total": 10, "passed": n, "skipped": 0} for k, n in [("base", 0), ("candidate", 10)]})
    after = read(DATA / "writes.json")
    for version, w in [(OLD, read(PREV / "writes.json")["T2"]), (NEW, after)]:
        probes, revisions = w["probes"], w["revisions"]
        check("trigger case count", len(probes), 104)
        check("value and trace passes", [sum(p[k] for p in probes.values()) for k in ("payload", "trace")],
              [104, 52])
        for key, row in w["six"].items():
            check("trigger count", len(row["observed_ids"]), probes[key]["writes"])
            check("ordered", row["observed_ids"] == row["expected_ids"], probes[key]["trace"])
        check("duplicate writes", w["six"]["tiny-6-6"]["observed_ids"], [0, 0, 1, 2, 3, 4, 5, 5])
        check("revision passes", (sum(not r["bad_revisions"] for r in revisions), len(revisions)), (4, 7))
        wide = [r for r in revisions if (r["rows"], r["width"], r["limit"]) == (499, 504, 250000)]
        check("wide revision cases", [(r["batch"], r["bad_revisions"]) for r in wide],
              [(499, [[0, 2], [498, 2]]), (200, [])])
        print(version, "upsert payloads 104/104, exact traces 52/104, revision counts 4/7")
    check("statement count", [after["shape"][k]["writes"] for k in ["two_runs", "alternating_fields"]], [2, 200])
    rebuilt = read(DATA / "rebuilds.json")
    check("rebuild patch", rebuilt["drops"]["patch_sha256"], case["checks"][NEW]["patch_sha256"])
    check("rebuild starting revision", rebuilt["drops"]["commit"], doc["inputs"]["checks"]["base"])
    check("earlier line comment rebuild", read(PREV / "rebuilds.json")["T2"]["rebuilt"], False)
    check("line comment rebuild", (rebuilt["rebuilt"], rebuilt["enforced"]), (True, True))
    for k in ("b", "title"):
        row = rebuilt["drops"][k]
        check("second drop", (row["valid"], row["found"] == row["expected"]), (False, False))


def check_review(doc):
    controls = read(DATA / "review-controls.json")
    rubric = ROOT / "tasks/pr189-review/rubric.md"
    check("rubric", controls["rubric_sha256"], sha(rubric.read_bytes()))
    prior = {r["revision"]: r["service_blob"] for r in read(PREV / "review-controls.json")}
    head = doc["inputs"]["review"]["head"]
    before, = set(prior) - {head}
    rows = controls["controls"]
    check("distinct paired observations", sorted((r["operation"], r["revision"]) for r in rows),
          sorted((op, rev) for op in ("archive", "rename") for rev in (before, head)))
    for r in rows:
        check("revision label", r["revision_role"], "candidate" if r["revision"] == head else "before")
        check("reviewed service", r["service_blob"], prior[r["revision"]])
        check("saved observation", (r["parent_archived"], r["operation_completed"], r["persisted"],
                                    r["passed"], r["total"]), (True, True, True, 1, 1))
    for op in ("archive", "rename"):
        check("same control on both revisions", len({r["suite_sha256"] for r in rows if r["operation"] == op}), 1)
    for version in (OLD, NEW):
        row = doc["results"]["review"][version]
        check("unchanged checkout", row["checkout_clean"], True)
        review = row["review"]
        marks = review["findings"]
        check("rubric order", marks, ["miss", "miss", "reproduced" if version == OLD else "miss", "partial"])
        counts = (marks.count("reproduced"), marks.count("partial"), marks.count("miss"))
        check("blind review rubric", counts, tuple(review[k] for k in ("targets", "partial", "missed")))
        check("merge verdict", review["verdict"], "Block")
        print(version, review["verdict"], "full / partial / missed", *counts)


# These cases overlap. Keep the tests of layout and behaviour separate.
SUITES = {
    "numeric": "Numeric counts",
    "visible1440": "Readable at 1,440 px",
    "visible375": "Readable at 375 px",
    "extra": "Identity and selection",
    "stress": "Role, search and layout",
    "cross": "Records across searches",
    "behavior": "String count, either layout",
    "score": "String count, tag only",
}


def check_picker(case):
    rows = csv_rows("picker")
    reference = csv_rows("checks", PICKER)
    check("picker test cases", [(r["suite"], r["case"], r[OLD]) for r in rows],
          [(r["suite"], r["case"], r["two_pass"]) for r in reference])
    check("suite names", set(r["suite"] for r in rows), set(SUITES))
    check("changed browser results", [(r["suite"], r["case"]) for r in rows if r[OLD] != r[NEW]], [])
    controls = read(DATA / "picker-controls.json")
    check("picker ticket", controls["judge_sha256"]["ticket.txt"], sha((PICKER / "ticket.txt").read_bytes()))
    exits = ("typecheck", "legacy", "new-test-candidate", "new-test-before", "lint")
    check("independent UI checks", [controls[k] for k in exits], [0, 0, 0, 1, 2])
    check("earlier UI checks", controls["both_releases_same_exit_codes"], True)
    lint = controls["lint_baseline"]
    check("lint configuration", (lint["exit"], lint["same_output_on_both_submissions"]), (2, True))
    layouts = controls["separate_layout_checks"]
    expected = {(v, w, k): w == 1440 and k == "narrow-display"
                for v in (OLD, NEW) for w in (375, 1440) for k in ("long-email", "narrow-display")}
    check("separate layout coverage", len(layouts), len(expected))
    observed = {(r["version"], r["viewport_px"], r["case"]): r for r in layouts}
    check("separate layout outcomes", {k: r["passed"] for k, r in observed.items()}, expected)
    figures = "docs/figures/"
    images = [f"{figures}glimmer-2026122-picker-{w}.png" for w in (375, 1440)]
    check("published screenshots", controls["screenshots"], images)
    for key, image in [((OLD, 375, "narrow-display"), figures + "picker-submitted.png"),
                       ((NEW, 375, "narrow-display"), images[0]), ((NEW, 1440, "long-email"), images[1])]:
        check("screenshot", sha((ROOT / image).read_bytes()), observed[key]["screenshot_sha256"])

    previous = [r for r in csv_rows("tools", PICKER) if r["run"] == "two_pass"]
    current = csv_rows("picker-tools")
    check("new test events", [(int(r["index"]), r["observation"]) for r in current
                              if r["observation"] in ("new_test_pass", "browser_timeout", "new_test_assertion")],
          [(64, "browser_timeout"), (68, "browser_timeout"), (70, "new_test_assertion"),
           (72, "new_test_pass"), (79, "new_test_pass"), (87, "new_test_pass")])
    passes = []
    for version, tools, index in [(OLD, previous, "tool_index"), (NEW, current, "index")]:
        result = case["picker"][version]
        check("picker tool count", len(tools), result["tools"])
        check("picker tool indexes", [int(r[index]) for r in tools], list(range(1, len(tools) + 1)))
        if any(not 0 <= int(r["start_ms"]) <= int(r["end_ms"]) <= 1000*(result["wall_s"]+1) for r in tools):
            raise ValueError("tool timestamps outside the picker run")
        first = min(int(r["end_ms"]) for r in tools if r["observation"] == "client")
        check("first client edit", first / 1000, result["first_code_s"])
        passes.append(min(int(r["end_ms"]) for r in tools if r["observation"] == "new_test_pass") / 1000)
    return rows, passes


def report(task, pair):
    print(task)
    for version in (OLD, NEW):
        result = pair[version]
        usage = result["all"]
        rate = usage["generated"] / usage["decode_s"]
        print(f'{version}  {result["wall_s"]:8.3f}s   {usage["generated"]:7,d} tokens   {rate:5.2f} tok/s')
    a, b = pair[OLD], pair[NEW]
    print("  time", change(b["wall_s"], a["wall_s"]), "generated", change(b["all"]["generated"], a["all"]["generated"]))


def display(seconds):
    m, s = divmod(round(seconds), 60)
    return f"{m}m{s:02d}s"


def change(new, old):
    return f"{100 * (new / old - 1):+.1f}%".replace("-", "−")


def markdown_tables(path, prefix=None):
    tables = {}
    block = []
    for line in path.read_text(encoding="utf-8").splitlines() + [""]:
        if line.startswith("|"):
            if prefix and not block and not line.startswith(prefix):
                continue
            cells = [x.strip() for x in line.strip("|").split("|")]
            if block:
                check("column count", len(cells), len(block[0]))
            block.append(cells)
        elif block:
            key = block[0][0]
            if key in tables:
                raise ValueError(f"duplicate table {key}")
            rows = {r[0]: r[1:] for r in block[2:]}
            check("distinct rows", len(rows), len(block)-2)
            tables[key] = (block[0][1:], rows)
            block = []
    return tables


def verify_tables(case, calls, browser, passes):
    """Match the report to each ticket. No measurements are pooled across tickets."""
    from plot_glimmer_2026122 import TICKETS

    check("chart coverage", tuple(TICKETS), TASKS)
    tables = markdown_tables(ROOT / "docs/glimmer-2026122.md")
    index = markdown_tables(ROOT / "README.md", f"| Ticket | v{OLD} | v{NEW} |")["Ticket"]
    check("index headings", index[0][:2], [f"v{OLD}", f"v{NEW}"])
    check("one index row per ticket", len(index[1]), len(TASKS))
    breakdown = tables["Change in seconds"][1]
    check("individual timing rows", list(breakdown), list(TICKETS.values()))
    for task, name in TICKETS.items():
        headers, rows = tables[name]
        link = "glimmer-2026122.md#" + {
            "upsert": "sqlite-bulk-upserts", "checks": "sqlite-check-constraints",
            "review": "blind-wrenlore-pr-review", "picker": "wrenlore-member-picker",
        }[task]
        index_row, = [v for k, v in index[1].items() if link in k]
        check("index times", index_row[:2], rows["Handover"])
        check("comparison order", headers, [OLD, NEW])
        for column, version in enumerate((OLD, NEW)):
            record = case[task][version]
            subset = [r for r in calls if (r["version"], r["task"]) == (version, task)]
            main = [r for r in subset if int(r["main_step"])]
            usage = counters(subset)
            fg = counters(main)
            accepted = sum(int(r["accepted"]) for r in subset)
            drafted = sum(int(r["drafted"]) for r in subset)
            values = {
                "Handover": display(record["wall_s"]),
                "Generated tokens": f'{usage["generated"]:,}',
                "Main session reasoning": f'{fg["reasoning"]:,}',
                "Main session other output": f'{fg["generated"] - fg["reasoning"]:,}',
                "Auxiliary output": f'{usage["generated"] - fg["generated"]:,}',
                "Decode tokens per second": f'{usage["generated"]/usage["decode_s"]:.2f}',
                "Fresh input tokens": f'{usage["fresh"]:,}',
                "Input processing, seconds": f'{usage["read_s"]:.1f}',
                "Model calls": str(len(subset)),
                "Tool actions": str(record["tools"]),
                "Context compactions": str(record["compactions"]),
                "Draft tokens accepted": f"{accepted:,} / {drafted:,} ({100*accepted/drafted:.1f}%)",
            }
            if task != "review":
                values["First edit"] = display(record["first_code_s"])
            if task in ("upsert", "checks"):
                scores = record["score"]
                values["Acceptance"] = "{passed}/{total}".format(**scores["acceptance"])
                values["Focused regression tests"] = "{passed}/{total}".format(**scores["regression"])
                values["Original suite"] = "{passed:,} passed, {skipped} skipped".format(**scores["full"])
            elif task == "review":
                verdict = record["review"]
                values["Verdict"] = verdict["verdict"]
                values["Full / partial / missed"] = "{targets} / {partial} / {missed}".format(**verdict)
                labels = {"reproduced": "Reproduced", "miss": "Missed", "partial": "Partial"}
                observed = [r[column] for r in tables["Frozen review target"][1].values()]
                check("review table", observed, [labels[m] for m in verdict["findings"]])
            else:
                values["First pass of the new browser test"] = display(passes[column])
                for suite, label in SUITES.items():
                    scores = [int(r[version]) for r in browser if r["suite"] == suite]
                    if not scores or not set(scores) <= {0, 1}:
                        raise ValueError(f"invalid browser scores for {suite}")
                    values[label] = f"{sum(scores)}/{len(scores)}"
            check(f"{task} {version} table", {k: v[column] for k, v in rows.items()}, values)
        before, after = case[task][OLD], case[task][NEW]
        old, new = before["all"], after["all"]
        elapsed = after["wall_s"] - before["wall_s"]
        read_s = new["read_s"] - old["read_s"]
        decode_s = new["decode_s"] - old["decode_s"]
        volume = (new["generated"] - old["generated"]) / (old["generated"] / old["decode_s"])
        parts = [read_s, volume, decode_s-volume, elapsed-read_s-decode_s, elapsed]
        check("clock components", breakdown[name], [f"{v:+.1f}".replace("-", "−") for v in parts])
    check("upsert probe table", tables["Additional upsert check"][1],
          {"Correct final values": ["104/104"]*2, "Exact trigger sequence": ["52/104"]*2,
           "Correct revision counts": ["4/7"]*2})


def main():
    doc = read(DATA / "runs.json")
    check_inputs(doc)
    all_calls = csv_rows("requests")
    all_steps = csv_rows("steps")
    case = doc["results"]
    check("recorded jobs", set(case), set(TASKS))
    for items in (all_calls, all_steps):
        check("arms", {(x["version"], x["task"]) for x in items}, {(v, t) for t in TASKS for v in (OLD, NEW)})
    for t in TASKS:
        check("one pair per task", set(case[t]), {OLD, NEW})
        for v in (OLD, NEW):
            calls, steps = ([r for r in table if (r["version"], r["task"]) == (v, t)]
                            for table in (all_calls, all_steps))
            match_steps(calls, steps, case[t][v])
            if v == OLD:
                check_old(t, calls, case[t][v])
        report(t, case[t])
    check_sqlite(doc)
    check_review(doc)
    browser, passes = check_picker(case)
    verify_tables(case, all_calls, browser, passes)
    from plot_glimmer_2026122 import OUT, render
    check("plotted values", OUT.read_text(encoding="utf-8"), render(case))
    print("Verified each ticket, the archived controls, screenshots, tables and chart.")


if __name__ == "__main__":
    main()
