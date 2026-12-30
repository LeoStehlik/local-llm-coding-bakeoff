"""Recompute the get_many trial summaries. See replay/ for independent patch execution."""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("25", "stock-mtp", "100", "900", "25p72")
BASE = "8c3da23ae856055a67bb5325364e52fde8074ec4"
EXE = "ff1c55aefe5ce0e706a1459f29dc535f5513c470da4adea59b25bed27a4d1139"
ADAPTERS = {
    "25": "38c750aad59a2b40c3cf935a9a03457859d3c73cfaac102aff3f6c2728f00c49",
    "100": "a3a3dd840b24bc933d15cd44bf2419454be4ed7e06f978f9e486d12bed90a8ed",
    "900": "289d4847c26f592db65613d86a67315206be8968eb5295167604d4329295e76f",
    "25p72": "0d8d30f71897d778d88fbff7a5608ac29d7d709ebb33358a8eb18869ebb5e2d7",
    "stock-mtp": None,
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
    check(run["limit_s"] == 1500 and run["rc"] in (0, 124), "cutoff")
    elapsed = (
        datetime.fromisoformat(run["stop_utc"])
        - datetime.fromisoformat(run["launch_utc"])
    ).total_seconds()
    check(abs(elapsed - run["container_s"]) < 0.2, "container time")
    if run["rc"] == 124:
        check(elapsed >= 1499.9, "cut short")
    w = d["worker"]
    check(w["binary"] == EXE and w["adapter"] == ADAPTERS[arm], "worker identity")
    check(w["mtp"] == (arm == "stock-mtp"), "drafting")
    check(w["params"]["spec"] == ("3" if w["mtp"] else "2"), "draft setting")
    check(w["params"]["loop-passes"] == (None if w["mtp"] else "2"), "passes")
    check(
        w["params"]["prefill"] == "4096" and w["params"]["max-context"] == "262144",
        "engine",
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
    if d["arm"] == "900":
        check(
            signal is not None and signal[0] == 30 and abs(signal[1] - 1099.89) < 0.002,
            "event timing",
        )
        pair = [25, 26] * 17 + [25]
        check(args[24:] == groups["result"][24:] == pair, "alternating reads")
        check(
            all(
                t["name"] == "read" and t["status"] == "completed" for t in events[24:]
            ),
            "read status",
        )
        check(groups["message"][-34:] == [5, 2] * 17, "text repetition")
        starts = events[24]["at_s"]
        ends = events[-1]["at_s"]
        print(
            f"  Final 35 actions alternate the same two reads over {ends - starts:.2f} s"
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
    if d["arm"] == "900":
        check(len(calls) == 54, "call count")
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
    if d["arm"] == "100":
        (s,) = [r for r in d["segments"] if r.get("tandem")]
        check(
            s["tandem"]["consecutive_in_text"] and s["tandem"]["whole"] == 35,
            "copies in text",
        )
        c = s["step"] - 1
        check(s["reported_reasoning"] == steps[c]["reasoning"], "persisted reasoning")
        a, b = [calls[i - 1] for i in step_ids[c : c + 2]]
        check(
            (a["n"], b["n"]) == (16, 17) and a["reused"] == b["reused"] == 23834,
            "consecutive request IDs",
        )
        print(
            f"  Next main request grew by {b['request_bytes'] - a['request_bytes']:,} bytes and {b['prompt'] - a['prompt']:,} input tokens. It reused {b['reused']:,} and read {b['timings']['prompt_n']:,}."
        )
        print(
            f"  Next prefill {b['timings']['prompt_ms'] / 1000:.3f} s and generation {b['timings']['predicted_ms'] / 1000:.3f} s"
        )
    ends = d["worker_ends"]
    extra = sum(
        e["tokens"] for r, e in zip(calls, ends, strict=False) if "completion" not in r
    )
    covered = sum(r["completion"] for r in completed)
    check(sum(x["tokens"] for x in ends) == covered + extra, "worker accounting")
    check(len(calls) == len(ends), "missing worker end")
    check(
        all(ends[r["n"] - 1]["cancelled"] for r in calls if "completion" not in r),
        "unexplained missing usage",
    )
    check(all(e["tokens"] >= 0 for e in ends), "worker counts")
    print(
        f"  Worker {covered + extra:,} generated, including {extra:,} outside final HTTP usage. {len(ends)}/{len(calls)} worker end records."
    )
    print(
        f"  Drafted {sum(r['timings']['draft_n'] for r in completed):,}, accepted {sum(r['timings']['draft_n_accepted'] for r in completed):,}"
    )
    if d["last_unclosed_progress"]:
        print(
            "  Additional partial turn, last observed thinking count",
            d["last_unclosed_progress"]["thinking"],
        )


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
    controls = read("grader-controls")
    for k, n in (("base", 0), ("positive", 20), ("per-row", 18)):
        g = controls[k]["acceptance"]
        check(grade(g) == n and g["total"] == 20 and not g["errors"], "grader control")
    check(grade(controls["base"]["upstream"]) == 1519, "reference tests")
    check(
        all(
            s.startswith("test_bulk_budget[")
            for s in controls["per-row"]["acceptance"]["failed"]
        ),
        "batching control",
    )
    print(
        "Arm           s  first edit  first 20/20  final  upstream  generated  reasoning  (main session, completed steps)"
    )
    limits = read("connection-limits")
    check(set(limits) == {"9", "33", "34"}, "connection limits")
    for n, g in limits.items():
        check(
            g["total"] == 1
            and grade(g) == int(n == "34")
            and g["failed"]
            == ([] if n == "34" else ["test_limit_and_composite_split"]),
            "connection split",
        )
    print("Stock on 17 pairs: failed with 9 or 33 variables, passed with 34.")
    identities = set()
    for arm in ARMS:
        d = read(arm)
        r = check_run(arm, d, sha(prompt.strip()))
        identities.add(
            (
                r["opencode_sha256"],
                d["requests"][1]["schema_sha256"],
                d["requests"][0]["request_sha256"],
                d["requests"][1]["request_sha256"],
            )
        )
        stats = d["stats"]
        u = d["grade"]["upstream"]
        print(
            f"{arm:<10} {r['container_s']:>7.2f} {d['first_snapshot_s']!s:>10} {d['first_green_s']!s:>11} {grade(d['grade']['acceptance']):>6} {grade(u):>8} {stats['generated']:>10,} {stats['reasoning']:>10,}"
        )
        activity(d)
    allcalls = [r for a in ARMS for r in read(a)["requests"]]
    check(
        len(allcalls) == 157 and sum(bool(x.get("done")) for x in allcalls) == 149,
        "stream ends",
    )
    check(
        sum(x.get("end") == "cancelled" and bool(x.get("done")) for x in allcalls)
        == 31,
        "relay closes",
    )
    check(
        all(("completion" in x) == bool(x.get("done")) for x in allcalls),
        "stream usage",
    )
    check(
        len(identities) == 1, "first two request digests, tool schemas or client differ"
    )
    print("Verified the records. Use replay/score.py to execute patches separately.")


if __name__ == "__main__":
    main()
