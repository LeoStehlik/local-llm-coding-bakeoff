"""Audit one matched SQLite repeat against the original published attempt."""

import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "low"
FIXTURES = HERE.parents[2] / "tasks" / "upsert"


def check(ok, what):
    if not ok:
        raise ValueError(what)


def load(path):
    return json.loads(path.read_bytes())


def tally(parts):
    copied = 0
    for part in parts:
        row = part["ids"]
        check(row["count"] >= 128 and row["windows"] == row["count"] - 63, "eligible segment")
        hit = row["tandem"]
        if hit:
            period = hit["period"]
            check(period >= 64 and hit["matched"] >= period and hit["offset"] >= 0, "tandem")
            check(hit["whole"] == 1 + hit["matched"] // period, "whole copies")
            check(hit["matched"] + period == hit["span"] <= row["count"] - hit["offset"], "span")
            copied += hit["matched"]
    return copied


def show(label, calls, parts, run):
    segs = [s for r in calls[1:] for s in r["segments"]]
    for s in segs:
        check(s["cached"] + s["fresh"] + s.get("unread", 0) == s["prompt"], "read")
        check(s["accepted"] == s["offered"] == 0, "no draft")
    generated = sum(s["output"] for s in segs)
    read = sum(s["read_ms"] for s in segs) / 1000
    decode = sum(s["decode_ms"] for s in segs) / 1000
    matched = tally(parts)
    print(
        label,
        "container s",
        run["container_s"],
        "calls",
        len(calls) - 1,
        "worker tokens",
        generated,
        "copied",
        matched,
        "read s",
        round(read, 3),
        "decode s",
        round(decode, 3),
        "decode tok/s",
        round(generated / decode, 2),
        "largest request",
        max(s["prompt"] for s in segs),
    )
    return generated, matched


def compare():
    old = load(OLD / "upsert.json")
    new = load(HERE / "receipt.json")
    historical = list(map(json.loads, (OLD / "requests.jsonl").read_text().splitlines()))
    check(
        old["identity"]["adapter"]
        != new["identity"]["adapter"]
        == load(HERE.parent / "action" / "receipt.json")["identity"]["adapter"],
        "which adapter",
    )
    for k in ("binary", "model", "params", "mode", "mtp"):
        check(old["identity"][k] == new["identity"][k], "same worker " + k)
    for k in (
        "limit_s",
        "task",
        "opencode_version",
        "opencode_sha256",
        "base",
        "prompt_sha256",
        "context",
        "model",
    ):
        check(new["run"][k] == old["run"][k], k)
    for f, h in dict(
        new["controls"], **{"check_upserts.py": new["evidence"]["check_upserts"]}
    ).items():
        check(hashlib.sha256((FIXTURES / f).read_bytes()).hexdigest() == h, f)
    prompt = (FIXTURES / "prompt.txt").read_text().strip().encode()
    check(hashlib.sha256(prompt).hexdigest() == new["run"]["prompt_sha256"], "user prompt")
    calls = new["calls"]
    check(new["run"]["limit_s"] == 1500 and new["run"]["container_s"] <= 1501, "same time cap")
    check(new["run"]["rc"] == new["raw"]["exit"] == (124 if new["raw"]["timed_out"] else 0), "exit")
    check(calls[0]["count"] == 2 and calls[0]["finish"] == "stop", "title")
    check(calls[1]["requestId"] == historical[1]["requestId"], "first coding request")
    for i, call in enumerate(calls):
        ref = historical[min(1, i)]
        check(call["n"] == i + 1 and call["target"] == ref["target"], "sequence")
        settings = call["settings"].copy()
        ref_settings = ref["settings"].copy()
        limit = settings.pop("max_tokens", None)
        ref_limit = ref_settings.pop("max_tokens", None)
        check(limit in ((ref_limit, 19660) if i else (None,)), "response limit")
        check(settings == ref_settings and settings["reasoning_effort"] == "low", "sampling")
        check(call["templateHash"] == ref["templateHash"], "tool definitions")
        r = call["native"]
        output = sum(s["output"] for s in r["segments"])
        check(
            output + 18 * (len(r["segments"]) - 1) + r["difference"] == r["server_count"],
            "native accounting",
        )
        check(not r["difference"] or r["cancelled"], "final cancellation")
        if call["prompt"] is not None:
            head = r["segments"][0]
            check((call["prompt"], call["reused"]) == (head["prompt"], head["cached"]), "input")
    print("Limits after title", dict(Counter(c["settings"]["max_tokens"] for c in calls[1:])))
    print(
        "Generated in shorter-limit calls",
        sum(
            s["output"]
            for c in calls[1:]
            if c["settings"]["max_tokens"] == 19660
            for s in c["native"]["segments"]
        ),
    )
    prior = show("Initial", historical, load(OLD / "repeats.json")["sqlite-two-low"], old["run"])
    check(prior == (42439, 31557), "historical arithmetic")
    current = show("Revised", [c["native"] for c in calls], new["repeats"], new["run"])
    check(current == (21464, 0) and len(new["repeats"]) == 16, "revised totals")
    check(
        all(c["completion"] == c["native"]["server_count"] for c in calls), "complete usage records"
    )
    check(
        calls[-1]["finish"] == "stop"
        and new["raw"]["idle_outcome"] == "succeeded"
        and new["run"]["rc"] == 0,
        "handover",
    )
    final = new["final_check"]
    check(
        final["final_source_sha256"] == new["early"]["patch"]["sha256"]
        and final["final_diff_sha256"] == new["run"]["patch_sha256"],
        "source unchanged after second edit",
    )
    assistant = [
        {"input": c["prompt"], "out": c["completion"], "reasoning": c["reasoning"]}
        for c in calls[1:]
        if c["settings"]["max_tokens"] == 32768
    ]
    check(
        assistant == final["assistant"] and len(assistant) == new["raw"]["assistant_rows"] == 41,
        "session reconciliation",
    )
    check(
        sum(v["out"] for v in assistant) == new["stats"]["generated"] == 20250
        and sum(v["reasoning"] for v in assistant) == new["stats"]["reasoning"] == 12829,
        "client totals",
    )
    check(new["stats"]["tool_actions"] == len(new["tools"]) == 43, "tool actions")
    check(
        new["stats"]["first_edit_s"]["code"] == 567.976 and 1105 < new["run"]["container_s"] < 1107,
        "edit and duration",
    )
    check(
        new["grade"]["acceptance"]["failed_cases"] == new["early"]["grade"]["acceptance"]["failed"]
        and final["focused_check"]["legacy"] == "KeyError: 'pk'"
        and final["focused_check"]["native"] == "pass",
        "failure",
    )
    check(
        new["grade"]["regression"]["passed"] == 157 and new["grade"]["acceptance"]["passed"] == 13,
        "final suite",
    )
    a = new["author_tests"]
    check(
        a["base"]["total"] == a["candidate"]["total"] == a["candidate"]["passed"] == 17
        and a["base"]["failures"] == 12
        and a["base"]["passed"] == 5
        and a["test_functions"] == 9,
        "test sensitivity",
    )
    check(
        new["batch"]
        == {
            "statement_sizes": [{"rows_per_statement": 1, "statements": 200}],
            "rows": 200,
            "writes": 200,
        }
        and new["order"] == {"integer_affinity": True, "same_key": True},
        "batch and order",
    )
    print(
        "Saved by client",
        new["stats"]["generated"],
        "additional worker output",
        current[0] - new["stats"]["generated"],
        "worker reduction percent",
        round(100 * (1 - current[0] / prior[0]), 2),
    )
    check(Counter(a["name"] for a in new["tools"]) == new["stats"]["counts"], "tools")
    check(len(new["samples"]) == new["stats"]["patch_samples"], "sampled edits")
    print(
        "Source changes sampled",
        len(new["samples"]),
        "first s",
        next((x["elapsed_s"] for x in new["samples"]), None),
    )
    if "early" in new:
        early = new["early"]
        check(
            new["samples"][1] == early["patch"]
            and early["patch"]["sha256"].startswith("13626ae48627"),
            "first complete implementation",
        )
        before = early["grade"]
        check(
            before["acceptance"]["passed"] == 13
            and before["acceptance"]["failed"]
            == ["test_upsert_all_mixed_columns_with_hash_id[True]"]
            and before["regression"]["passed"] == 157,
            "initial grades",
        )
        print("Second source snapshot seconds", early["patch"]["elapsed_s"], "13/14 and 157/157")
    if not new["patch_bytes"]:
        check(
            new["run"]["patch_sha256"] == hashlib.sha256(b"").hexdigest() and not new["grade"],
            "empty patch",
        )
        print("No patch at handover or cutoff.")
    if new["grade"]:
        for category, n in [("acceptance", 14), ("regression", 157)]:
            v = new["grade"][category]
            check(n == v["total"], category + " totals")
            check(0 <= v["passed"] <= n and v["rc"] in (0, 1), category + " outcomes")
            print(category, v["passed"], "/", n)
    if "writes" in new:
        write = new["writes"]
        check(len(write["probes"]) == 104 and len(write["revisions"]) == 7, "additional tasks")
        ok = [sum(x[k] for x in write["probes"].values()) for k in ("payload", "trace")]
        ok.append(sum(v["payload_ok"] and not v["bad_revisions"] for v in write["revisions"]))
        check(new["writes_exit"] == int(ok != [104, 104, 7]), "write checks")
        print("Final values", ok[0], "/104. Ordered writes", ok[1], "/104. Revisions", ok[2], "/7.")


if __name__ == "__main__":
    compare()
