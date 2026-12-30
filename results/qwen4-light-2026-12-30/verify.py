"""Recompute the get_many trial summaries. See replay/ for independent patch execution."""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("one", "two")
BASE = "8c3da23ae856055a67bb5325364e52fde8074ec4"
EXE = "42d07b712d9a1ef2908b193eeb9f3800be85d4470c9332148d287556489d7679"
ADAPTERS = {
    "one": None,
    "two": "c50b2f5912334db5d1541a98051aa98250530997255ab5b55f3f38a2eae0dbd8",
}
SETTINGS = {
    "min_p": 0,
    "presence_penalty": 0,
    "reasoning_effort": "low",
    "repeat_penalty": 1,
    "temperature": 0.2,
    "top_k": 20,
    "top_p": 0.95,
}


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def read(name):
    return json.loads((HERE / "measurements" / (name + ".json")).read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def grade(g):
    check(
        len(g["failed"]) + len(g["errors"]) + g["passed"] + g["skipped"] == g["total"],
        "pytest counts",
    )
    check(g["rc"] != 0 or not (g["errors"] or g["failed"]), "pytest exit")
    return g["passed"]


def green(g):
    return grade(g) == g["total"] == 20 and g["rc"] == 0


def check_run(arm, d, prompt):
    run = d["run"]
    check(
        d["arm"] == arm and run["base"] == BASE and run["task"] == "getmany", "ticket"
    )
    check(run["prompt_sha256"] == prompt and d["settings"] == SETTINGS, "input")
    check(run["opencode_version"] == "2.6.7" and run["context"] == 131072, "client")
    patch = (HERE / "patches" / (arm + ".patch")).read_bytes()
    check(sha(patch) == run["patch_sha256"], "patch digest")
    check(
        set(d["files"])
        == {
            r.split()[2][2:].decode()
            for r in patch.splitlines()
            if r.startswith(b"diff --git ")
        },
        "changed files",
    )
    check(run["limit_s"] == 4200 and run["rc"] in (0, 124), "cutoff")
    elapsed = (
        datetime.fromisoformat(run["stop_utc"])
        - datetime.fromisoformat(run["launch_utc"])
    ).total_seconds()
    check(abs(elapsed - run["container_s"]) < 0.2, "container time")

    check(
        run["opencode_sha256"]
        == "e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f",
        "client digest",
    )
    check(d["token_cap"] == 65536, "fixed allowance")
    if run["rc"] == 124:
        check(elapsed >= 4199.9 or d["token_limit_reached"], "cut short")
    w = d["worker"]
    check(w["binary"] == EXE and w["adapter"] == ADAPTERS[arm], "worker identity")
    check(not w["mtp"] and w["params"]["suffix-draft"] == "0", "drafting")
    check(
        w["mode"] == arm
        and w["params"]["loop-passes"] == (None if arm == "one" else "2"),
        "passes",
    )
    check(w["params"]["kv"] == "int8" and w["params"]["spec"] == "2", "decode settings")
    check(
        (w["params"]["max-context"], w["params"]["prefill"]) == ("262144", "4096"),
        "context",
    )
    check(
        (
            w["params"]["prompt-cache"],
            w["params"]["conversation-cache-mib"],
            w["params"]["conversation-spill-mib"],
        )
        == ("6", "8192", "0"),
        "cache",
    )
    samples = d["snapshots"]
    clock = [s["elapsed_s"] for s in samples]
    check(clock == sorted(clock), "sampling")
    check(d["first_snapshot_s"] == (clock[0] if clock else None), "first observed edit")
    first = next(
        (
            s["elapsed_s"]
            for s in samples
            if green(s["acceptance"]) and s["elapsed_s"] <= run["limit_s"]
        ),
        None,
    )
    check(first == d["first_green_s"], "first passing sample")
    check(d["grade"]["acceptance"]["total"] == 20, "acceptance count")
    for g in d["grade"].values():
        grade(g)
    if d["author_files"]:
        grade(d["author_grade"])
        check(set(d["author_files"]) <= set(d["files"]), "author test paths")
    else:
        check(d["author_grade"] is None, "author controls")
    return run


def check_groups(d):
    """IDs in each sequence refer to its first identical event, one based."""
    events = d["tools"]
    groups = d["first_occurrences"]
    check(set(groups) == {"argument", "result", "message"}, "event groups")
    for kind, labels in groups.items():
        check(
            len(labels)
            == (len(events) if kind != "message" else d["stats"]["text_parts"]),
            "group sizes",
        )
        for i, k in enumerate(labels, 1):
            check(type(k) is int and 1 <= k <= i and labels[k - 1] == k, "first use")
            if kind != "message":
                check(events[k - 1]["name"] == events[i - 1]["name"], "tool group")
    args = groups["argument"]
    print(f"  {len(set(args))} distinct tool inputs among {len(args)} calls")
    # Post-hoc observation. This rule did not run during the experiments.
    seq = list(zip(args, groups["result"], strict=True))
    start = (
        datetime.fromisoformat(d["run"]["start_utc"])
        - datetime.fromisoformat(d["run"]["launch_utc"])
    ).total_seconds()
    signal = next(
        (
            (i, start + events[i - 1]["at_s"])
            for i in range(6, len(seq) + 1)
            if seq[i - 1] != seq[i - 2]
            and seq[i - 6 : i] == seq[i - 2 : i] * 3
            and all(
                e["name"] == "read" and e["status"] == "completed"
                for e in events[i - 6 : i]
            )
        ),
        None,
    )
    if signal is not None:
        print(
            f"  First three identical pairs of reads at tool {signal[0]}, {signal[1]:.3f} s"
        )


def activity(d):
    stats = d["stats"]
    check_groups(d)
    check(
        len(d["tools"]) == stats["tool_actions"]
        and Counter(x["name"] for x in d["tools"]) == stats["counts"],
        "tools",
    )
    steps = [s["tokens"] for s in d["steps"]]
    check(len(steps) == stats["steps"], "finished step count")
    check(sum(t["input"] for t in steps) == stats["uncached"], "fresh inputs")
    check(sum(t["cache"]["read"] for t in steps) == stats["cached"], "reused inputs")
    reasoning = sum(t.get("reasoning", 0) for t in steps)
    generated = sum(t["output"] for t in steps) + reasoning
    check(
        generated == stats["generated"] and reasoning == stats["reasoning"],
        "OpenCode completion totals",
    )
    calls = d["requests"]
    check(all(0 < x["request_bytes"] <= 33554432 for x in calls), "request size")
    check([x["n"] for x in calls] == list(range(1, 1 + len(calls))), "request numbers")
    check(calls[0]["tools"] == 0 and calls[1]["tools"] == 12, "initial request types")
    check(
        len({r["request_sha256"] for r in calls}) == len(calls),
        "duplicate request body",
    )
    check(all(x["status"] == 200 for x in calls), "HTTP status")
    check(
        all(x.get("done") is True for x in calls if "completion" in x),
        "stream completion",
    )
    check(all("completion" in r for r in calls[:-2]), "missing early HTTP usage")

    used = 0
    check(len(calls) == len(d["worker_ends"]), "worker complete")
    check(d["last_unclosed_progress"] is None, "incomplete response")
    for r in calls:
        check(
            r["allowance"] == min(32768, r["requestedTokens"] or 32768, 65536 - used),
            "remaining allowance",
        )
        check(
            0 < r["completion"] <= r["allowance"] and not r["invalid"] and r["done"],
            "usage",
        )
        check(r["before"] == used, "counter start")
        used += r["completion"]
        check(r["used"] == used and used <= 65536, "counter end")
        check(r["end"] in ("complete", "cancelled") and r["finish"], "finish reason")
    if d["token_limit_reached"]:
        check(used == 65536, "termination")
    print(
        f"  Transport warnings {d['reset_warnings']}, complete streams marked cancelled {sum(bool(r.get('done')) and r['end'] == 'cancelled' for r in calls)}"
    )
    completed = [x for x in calls if "completion" in x]
    check(
        all(r["total"] == r["prompt"] + r["completion"] for r in completed),
        "token sums",
    )
    for r in completed:
        check(
            0 <= r["reused"] <= r["prompt"] and 0 <= r["reasoning"] <= r["completion"],
            "usage",
        )
        t = r["timings"]
        check(
            t["cache_n"] == r["reused"] and t["prompt_n"] + r["reused"] == r["prompt"],
            "cache",
        )
        check(t["predicted_n"] == r["completion"], "decode")
        if not d["worker"]["mtp"]:
            check(t["draft_n"] == 0, "unexpected drafting")
    check(len(d["worker_ends"]) <= len(calls), "extra worker turn")
    for x, e in zip(calls, d["worker_ends"], strict=False):
        if "completion" in x:
            check(x["completion"] == e["tokens"], "server/client completion")
    # Even HTTP calls that expose the full tool schema can sit outside
    # OpenCode's step events. Match usage tuples rather than guessing by type.
    step_ids = []
    for t in steps:
        token_key = (
            t["input"] + t["cache"]["read"],
            t["cache"]["read"],
            t["output"] + t.get("reasoning", 0),
            t.get("reasoning", 0),
        )
        matches = [
            r["n"]
            for r in completed
            if (r["prompt"], r["reused"], r["completion"], r["reasoning"]) == token_key
        ]
        check(len(matches) == 1, "ambiguous or missing step")
        step_ids.append(matches[0])
    check(step_ids == sorted(set(step_ids)), "step order")
    other = [r for r in completed if r["n"] not in step_ids]
    auxiliary = sum(r["completion"] for r in other)
    check(
        generated + auxiliary == sum(r["completion"] for r in completed),
        "matched completions",
    )
    if other:
        print(
            "  Additional usage records (request, output)",
            [(r["n"], r["completion"]) for r in other],
        )
    check(
        sum(r["completion"] for r in completed)
        == d["client_session"]["output"] + d["client_session"]["reasoning"],
        "total session usage",
    )
    check(
        all(0 <= r["repeat_256"] <= r["count"] for r in d["segments"]),
        "separated copies",
    )
    cycles = []
    for r in d["segments"]:
        q = r.get("tandem")
        if q:
            check(
                q["period"] >= 64
                and q["whole"] >= 2
                and q["span"] == q["period"] + q["matched"]
                and q["whole"] == q["span"] // q["period"],
                "cycle",
            )
            check(q["offset"] + q["span"] <= r["count"], "cycle extent")
            check(q["utf8_bytes"] >= q["characters"] > 0, "passage size")
            check(isinstance(q["consecutive_in_text"], bool), "text check")
            print(
                f"  Step {r['step']}, {q['whole']} copies of {q['period']} tokens, {q['characters']} characters, confirmed in text {q['consecutive_in_text']}"
            )
            cycles.append(q["matched"])
    print(
        f"  {len(completed)}/{len(calls)} usage records, {stats['tool_actions']} actions, {len(d['compactions'])} compactions, {len(cycles)} segments with a tandem"
    )
    print(
        f"  All reported output {sum(x['completion'] for x in completed):,}, including {auxiliary:,} outside main steps"
    )
    print(
        f"  Prefill {sum(r['timings']['prompt_ms'] for r in completed) / 1000:.2f} s, decode {sum(r['timings']['predicted_ms'] for r in completed) / 1000:.2f} s, reported requests only"
    )

    print(
        f"  Accepted {grade(d['grade']['acceptance'])}/20. Upstream {grade(d['grade']['upstream'])}."
    )
    return step_ids


def epoch(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()  # noqa: FURB162 - Python 3.10


def timing(d):
    run = d["run"]
    launch = epoch(run["launch_utc"])
    rows = d["requests"]

    def at(t):
        past = [r for r in rows if epoch(r["utc"]) - launch + r["wallMs"] / 1000 <= t]
        return past[-1]["used"] if past else 0

    elapsed = run["container_s"]
    snap = [q for q in d["snapshots"] if q["elapsed_s"] <= 1500]
    score = (
        grade(d["grade"]["acceptance"])
        if elapsed <= 1500
        else (grade(snap[-1]["acceptance"]) if snap else 0)
    )
    first = d["first_snapshot_s"]
    passed = d["first_green_s"]
    if d["arm"] == "two":
        check(len(d["snapshots"]) == 2, "two distinct source changes")
        early, late = d["snapshots"]
        first_patch = (HERE / "patches/import-only.patch").read_bytes()
        check(sha(first_patch) == early["sha256"], "early source")
        check(grade(early["acceptance"]) == 0, "import alone")
        check(late["sha256"] == run["patch_sha256"], "working sample")
        check(passed is not None and at(passed) == 59967, "output when green")
        print(f"  First passing sample at {passed} s and {at(passed):,} completed tokens.")
    n = len(rows)
    check(
        all(
            epoch(r["utc"]) >= launch
            and epoch(r["utc"]) + r["wallMs"] / 1000 <= launch + elapsed + 1
            for r in rows
        ),
        "response times",
    )
    info = {
        "first_s": first,
        "first_observed_complete_tokens": at(first) if first is not None else None,
        "score_25min": score,
        "complete_tokens_25min": at(1500),
        "wall_s": elapsed,
        "calls": n,
        "generated": rows[-1]["used"],
        "reasoning": sum(r["reasoning"] for r in rows),
        "prefill_s": sum(r["timings"]["prompt_ms"] for r in rows) / 1000,
        "decode_s": sum(r["timings"]["predicted_ms"] for r in rows) / 1000,
        "tools": len(d["tools"]),
        "score": grade(d["grade"]["acceptance"]),
        "extra": grade(d["grade"]["upstream"]),
        "handover": run["rc"] == 0,
    }
    print("  By 25 minutes", score, "/20 from", at(1500), "completed output tokens")
    print(
        "  First implementation observed",
        first,
        "s,",
        info["first_observed_complete_tokens"],
        "completed tokens. Container wall",
        elapsed,
        "s",
    )
    return info


def extension():
    # Keep the extra clock separate from both 65,536-token trials.
    d = read("continued")
    main = read("two")
    r, worker, h = d["run"], d["worker"], d["history"]
    check(h["verbatim_prefix_rows"] == h["initial_messages"] == 33, "event history")
    check(h["same_session"] and h["prefix_verified"], "session continuity")
    check(h["follow_up"] == "Continue.", "unexpected instruction")
    check(h["initial_patch_sha256"] == main["run"]["patch_sha256"], "initial diff")
    check(worker == main["worker"], "continuation identity")
    for key in ("opencode_version", "opencode_sha256", "base", "model", "context"):
        check(r[key] == main["run"][key], "continuation configuration")
    check(abs(d["base_epoch"] - epoch(main["run"]["launch_utc"])) < 0.005, "start")
    check(d["deadline_epoch"] == d["base_epoch"] + 2700, "deadline")
    check(d["original_cut"] <= d["launch_epoch"] < d["cut_epoch"], "order")
    check(abs(d["launch_epoch"] + r["limit_s"] - d["deadline_epoch"]) < 0.01, "time left")
    check(abs(d["cut_epoch"] - d["base_epoch"] - d["wall_from_start_s"]) < 0.01, "wall time")
    check(d["wall_from_start_s"] < 2701, "overrun")
    check(not d["timed_out"] or abs(d["wall_from_start_s"] - 2700) < 1, "timer")
    patch = (HERE / "patches/continued.patch").read_bytes()
    check(sha(patch) == r["patch_sha256"], "continued patch")
    sections = patch.split(b"diff --git ")[1:]
    names = [s.split()[0].decode()[2:] for s in sections]
    check(set(names) == set(d["files"]), "continued files")
    source = b"".join(
        b"diff --git " + s for s, n in zip(sections, names, strict=True)
        if n.startswith("sqlite_utils/")
    )
    check(sha(source) == d["implementation_sha256"], "source hash")
    check(set(d["author_files"]) <= set(names), "test files")
    check(bool(d["author_grade"]) == bool(d["author_files"]), "author grade")
    if d["author_grade"]:
        grade(d["author_grade"])
    check(grade(d["grade"]["acceptance"]) <= 20, "continued acceptance")
    grade(d["grade"]["upstream"])
    delivered = 0
    count = 0
    calls = d["requests"]
    for i, t in enumerate(calls, 1):
        check(all(t["settings"][k] == v for k, v in SETTINGS.items()), "sampling")
        check(t["n"] == i, "request order")
        if t.get("done") and type(t.get("completion")) is int:
            check(not t["invalid"] and t["status"] == 200, "completed response")
            delivered += t["completion"]
            count += 1
        else:
            check(i == len(calls), "only final response may be incomplete")
    ends = d["worker_ends"]
    check(len(ends) == len(calls) == count + 1, "final interruption")
    check(all(c["completion"] == r["tokens"] and not r["cancelled"]
              for c, r in zip(calls[:-1], ends[:-1], strict=True)), "completed output")
    check(ends[-1]["cancelled"] and ends[-1]["tokens"] == 1699, "cancelled output")
    check(delivered == 6771 and delivered + ends[-1]["tokens"] == 8470, "extra output")
    check(d["implementation_sha256"] == main["run"]["patch_sha256"], "same source")
    check(d["grade"] == main["grade"] and not d["author_files"], "same results")
    print(f"Continuation only. {d['wall_from_start_s']:.2f} s from the original start.")
    print(f"Another {delivered:,} tokens in {count} completed calls out of {len(calls)}.")
    print(f"Same source as at the budget limit: {sha(source) == h['initial_patch_sha256']}")


def name_checks():
    # Do not include these examples in either acceptance score.
    observed = read("names-after")
    check(set(observed) == {"positive", "two", "continued"}, "table-name probes")
    for arm, metrics in observed.items():
        check(metrics["total"] == 3, "extra cases")
        expected = "__input" if arm == "positive" else "_k"
        check(metrics["failed"] == [f"test_name_matches_query_alias[{expected}]"], "name collision")
        print(f"Separate table-name check. {arm} {grade(metrics)}/3")



def main():
    prompt = (HERE / "task/prompt.txt").read_bytes()
    check(
        sha(prompt)
        == "b294880e9181fb46b4d3e572180d493fe65c68617b95cb08209acf3d5f5769e3",
        "task text",
    )
    tests = (HERE / "task/test_get_many_hidden.py").read_bytes()
    check(
        sha(tests)
        == "b900d042a96ba72911aaf2cc4ada0a126aacad38f8ad02767a0e44b5a9d60892",
        "acceptance suite",
    )
    effort = read("effort")
    check(effort["tests"] == 20 and not effort["skipped"], "effort tests")
    cases = effort["profiles"]
    check(
        {n: d["effort"] for n, d in cases.items()}
        == {"default": "high", "low": "low", "xhigh": "xhigh"},
        "effort precedence",
    )
    check(
        len({d["prompt_sha256"] for d in cases.values()}) == 3,
        "distinct effort prompts",
    )
    controls = read("grader-controls")
    for k, n in (("base", 0), ("positive", 20), ("per-row", 18)):
        g = controls[k]["acceptance"]
        check(grade(g) == n and g["total"] == 20 and not g["errors"], "grader control")
    check(grade(controls["base"]["upstream"]) == 1519, "reference tests")
    shared = set()
    for arm in ARMS:
        print(arm)
        d = read(arm)
        r = check_run(arm, d, sha(prompt.strip()))
        activity(d)
        timing(d)
        shared.add(
            (
                r["opencode_sha256"],
                d["requests"][1]["schema_sha256"],
                d["requests"][0]["request_sha256"],
                d["requests"][1]["request_sha256"],
            )
        )
    check(len(shared) == 1, "initial request bodies and tool schema")
    extension()
    name_checks()
    print("Both receipts reconcile. See replay/ to run tests on the submitted code.")


if __name__ == "__main__":
    main()
