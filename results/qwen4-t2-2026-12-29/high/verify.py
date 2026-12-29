"""Check high reasoning on the same adapter and SQLite ticket as the low attempt."""

import hashlib
import runpy
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "retry"
helpers = runpy.run_path(str(BASE / "verify.py"))
check, load, show = (helpers[k] for k in ("check", "load", "show"))


def milestones(job):
    lag = job["final_check"]["start_lag_s"]
    check(0 <= lag < 30, "client setup")
    check(set(job["milestones"]) == {"1106", "1500", "1800", "2220", "2700", "3000"}, "cut points")
    for name, row in job["milestones"].items():
        t = int(name)
        check(row["running"] == (t < job["run"]["container_s"]), "cut state")
        changes = [r for r in job["samples"] if r["elapsed_s"] + lag <= t]
        acts = [r for r in job["tools"] if r["at_s"] + lag <= t]
        check((changes[-1] if changes else None) == row["source_at_or_before"], "source sample")
        check(
            row["tools"] == len(acts)
            and sum(bool(r.get("edit")) for r in acts) == row["edit_actions"],
            "action count",
        )
        steps = [step for step in job["final_check"]["steps"] if step["at_s"] + lag <= t]
        check(len(steps) == row["finished_steps"], "finished step count")
        for field in ("generated", "reasoning"):
            check(sum(s[field] for s in steps) == row[field], "finished step " + field)
        print(
            t,
            "seconds",
            len(changes),
            "source samples,",
            len(acts),
            "tool actions,",
            "running" if row["running"] else "stopped",
        )
        for k, r in row.get("sample_score", {}).items():
            check(
                0 <= r["passed"] <= r["total"] == {"acceptance": 14, "regression": 157}[k],
                "snapshot " + k,
            )


def accounting(job, effort):
    calls = job["calls"]
    check(calls[0]["count"] == 2 and calls[0]["finish"] == "stop", "title")
    check(job["raw"]["exit"] == job["run"]["rc"] == (124 if job["raw"]["timed_out"] else 0), "exit")
    for i, c in enumerate(calls, 1):
        check(i == c["n"] and c["settings"]["reasoning_effort"] == effort, "request effort")
        check(c["target"] == job["identity"]["model"], "model")
        n = c["native"]
        pieces = n["segments"]
        check(
            sum(s["output"] for s in pieces) + 18 * (len(pieces) - 1) + n["difference"]
            == n["server_count"],
            "native accounting",
        )
        check(not n["difference"] or n["cancelled"], "cancellation")
        if c.get("prompt") is not None:
            check(
                (pieces[0]["prompt"], pieces[0]["cached"]) == (c["prompt"], c["reused"]),
                "prompt and cache",
            )
    check(job["stats"]["counts"] == Counter(t["name"] for t in job["tools"]), "tools")
    check(len(job["samples"]) == job["stats"]["patch_samples"], "sample count")
    print(
        "First recorded source edit",
        job["stats"]["first_edit_s"].get("code"),
        "s. First sample",
        next((s["elapsed_s"] for s in job["samples"]), None),
    )
    result = show(effort, [r["native"] for r in calls], job["repeats"], job["run"])
    print(
        "Saved task tokens",
        job["raw"]["recorded_generated_tokens"],
        "tools",
        len(job["tools"]),
        "compactions",
        job["compactions"],
    )
    return result


def compare():
    low = load(BASE / "receipt.json")
    high = load(HERE / "receipt.json")
    for k in (
        "opencode_version",
        "opencode_sha256",
        "context",
        "base",
        "prompt_sha256",
        "task",
        "model",
    ):
        check(low["run"][k] == high["run"][k], k)
    for k in ("adapter", "binary", "mode", "model", "mtp", "params"):
        check(low["identity"][k] == high["identity"][k], "same worker " + k)
    check(low["controls"] == high["controls"], "same grader")
    check(low["run"]["limit_s"] == 1500 and high["run"]["limit_s"] == 3600, "time limits")
    extension = high["final_check"]["extension"]
    check(high["run"]["original_limit_s"] == extension["original_seconds"] == 2700, "initial timer")
    check(
        extension["seconds"] == extension["deadline_epoch"] - extension["epoch"] == 3600,
        "elapsed cap",
    )
    check(
        0 < extension["activated_s"] < 2700
        and extension["activated_s"] <= extension["resumed_s"] <= 3601,
        "live extension",
    )
    check(high["run"]["container_s"] <= 3601, "elapsed")
    if high["raw"]["timed_out"]:
        check(
            extension["trigger"] == "deadline" and high["run"]["container_s"] >= 3599,
            "one-hour cutoff",
        )
    else:
        check(extension["trigger"] == "cli_exit", "early handover")
    check(
        sum(s["generated"] for s in high["final_check"]["steps"]) == high["stats"]["generated"],
        "completed step tokens",
    )
    check(
        sum(s["reasoning"] for s in high["final_check"]["steps"]) == high["stats"]["reasoning"],
        "completed step reasoning",
    )
    check(
        high["calls"][1]["lowEquivalent"] == low["calls"][1]["requestId"],
        "same first task request after changing the effort word",
    )
    check(low["calls"][1]["requestId"] != high["calls"][1]["requestId"], "effort changed")
    check(len(set(high["rendering"]["render"].values())) == 3, "distinct effort headers")
    check(low["evidence"]["docker_image"] == high["evidence"]["docker_image"], "image")
    for f, h in dict(
        high["controls"], **{"check_upserts.py": high["evidence"]["check_upserts"]}
    ).items():
        check(hashlib.sha256((helpers["FIXTURES"] / f).read_bytes()).hexdigest() == h, f)
    for i, call in enumerate(high["calls"]):
        ref = low["calls"][min(i, 1)]
        check(call["originalEffort"] == "high", "requested effort")
        check(call["templateHash"] == ref["templateHash"], "tool definitions")
        before, after = (r["settings"].copy() for r in (ref, call))
        check(
            before.pop("reasoning_effort") == "low" and after.pop("reasoning_effort") == "high",
            "effort change",
        )
        before.pop("max_tokens", None)
        limit = after.pop("max_tokens", None)
        check(
            (type(limit) == int and 0 < limit <= 32768) if i else limit is None,
            "OpenCode output cap",
        )
        check(after == before, "same sampler")
    check(high["final_check"]["final_diff_sha256"] == high["run"]["patch_sha256"], "final diff")
    a = accounting(low, "low")
    b = accounting(high, "high")
    check(a == (21464, 0), "reference tokens")
    check(b == (91904, 26567) and len(high["repeats"]) == 21, "worker tokens and copies")
    check(
        high["stats"]["tool_actions"] == len(high["tools"]) == 62 and high["compactions"] == 1,
        "activity",
    )
    check(
        len(high["calls"]) == 58
        and high["calls"][-1]["native"]["cancelled"]
        and high["calls"][-1]["native"]["server_count"] == 0,
        "interruption during prefill",
    )
    check(
        high["samples"][-1]["sha256"] == high["final_check"]["final_source_sha256"],
        "last source sample",
    )
    client = high["final_check"]["assistant"]
    used = [c for c in high["calls"][1:] if c["n"] not in (22, 58)]
    check(len(used) == len(client) == 55, "matched client records")
    for x, y in zip(used, client, strict=True):
        check(
            (x["prompt"], x["completion"], x["reasoning"])
            == (y["input"], y["out"], y["reasoning"]),
            "client row",
        )
    saved = sum(x["out"] for x in client)
    check(
        sum(x["reasoning"] for x in client) == high["stats"]["reasoning"] == 80951,
        "reasoning subset",
    )
    extra = high["calls"][21]
    check(
        extra["completion"] == 1905 and extra["settings"]["max_tokens"] == 19660, "extra response"
    )
    check(extra["started_s"] + extra["wallMs"] / 1000 > high["calls"][22]["started_s"], "overlap")
    check(
        saved == high["stats"]["generated"] == 90035
        and saved + extra["completion"] - 2 * 18 == b[0],
        "session to worker",
    )
    print("High relative to low output", round(b[0] / a[0], 3))
    milestones(high)
    points = high["milestones"]
    check(points["1106"]["tools"] == 29 and points["1800"]["tools"] == 31, "early tools")
    check(
        points["2700"]["source_at_or_before"] == points["2220"]["source_at_or_before"],
        "45-minute snapshot",
    )
    third = points["3000"]
    check(third["source_at_or_before"]["sha256"].startswith("cb78dbaa10b781"), "50-minute snapshot")
    check(
        third["sample_score"]["acceptance"]["passed"] == 7
        and third["sample_score"]["regression"]["passed"] == 153,
        "50-minute score",
    )
    cross = high["cycle_comparison"]
    check(
        cross["period"] == 1382
        and cross["rotation_ids"] == 1140
        and not cross["first_two_equal_without_shift"],
        "phase",
    )
    check(cross["first"] != cross["second"] == cross["first_rotated"], "aligned period digests")
    hits = [r["ids"]["tandem"] for r in high["repeats"] if r["ids"]["tandem"]]
    for i, offset, span, blocks, remain, limit in [
        (26, 17055, 7521, 5, 611, 24576),
        (29, 2144, 21810, 15, 1080, 23954),
    ]:
        c = high["calls"][i]
        row = next(h for h in hits if (h["offset"], h["span"]) == (offset, span))
        check(row["period"] == cross["period"] and row["whole"] == blocks, "exact period repeats")
        check(
            offset + span == limit == c["native"]["segments"][0]["output"],
            "copy reaches phase boundary",
        )
        check(
            span == blocks * row["period"] + remain and row["matched"] == span - row["period"],
            "copied positions",
        )
        check(c["settings"]["max_tokens"] - c["settings"]["max_tokens"] // 4 == limit, "budget")
    check(
        sum(c["wallMs"] for c in (high["calls"][26], high["calls"][29])) == 1663336,
        "two long calls",
    )
    check(high["stats"]["first_edit_s"]["code"] == 2133.021, "first edit")
    check(high["milestones"]["1800"]["source_at_or_before"] is None, "half hour")
    second = high["milestones"]["2220"]
    check(
        second["source_at_or_before"]["sha256"].startswith("f91ca059664988"), "37-minute snapshot"
    )
    check(
        second["sample_score"]["acceptance"]["passed"] == 1
        and second["sample_score"]["regression"]["passed"] == 157,
        "37-minute score",
    )
    for row in high["milestones"].values():
        sample = row["source_at_or_before"]
        if (
            sample
            and sample["sha256"] == high["final_check"]["final_source_sha256"]
            and high["grade"]
            and "sample_score" in row
        ):
            for k, fields in row["sample_score"].items():
                check(
                    all(high["grade"][k][field] == v for field, v in fields.items()),
                    "identical source grade",
                )
    check(
        high["calls"][1]["settings"]["max_tokens"]
        == low["calls"][1]["settings"]["max_tokens"]
        == 32768,
        "first response cap",
    )
    requests = high["calls"][1:]
    repeated = high["repeats"]
    # This repeat ended when the server closed its thinking phase.
    turn = high["calls"][26]
    check(turn["n"] == 27 and turn["wallMs"] == 830681 and turn["completion"] == 24818, "long read")
    check(
        [seg["output"] for seg in turn["native"]["segments"]] == [24576, 224], "reasoning boundary"
    )
    check(
        any(
            r["ids"]["count"] == 24592
            and r["ids"]["tandem"]
            == {"offset": 17055, "period": 1382, "whole": 5, "span": 7521, "matched": 6139}
            for r in repeated
        ),
        "repeated span",
    )
    check(all(0 <= c["started_s"] <= high["run"]["container_s"] for c in requests), "request times")
    print(
        "Different response limits in high",
        dict(Counter(c["settings"]["max_tokens"] for c in requests)),
    )
    print(
        "Consecutive copies after the initial passage",
        [
            (r["ids"]["tandem"]["period"], r["ids"]["tandem"]["matched"])
            for r in repeated
            if r["ids"]["tandem"]
        ],
    )
    if high["grade"] is None:
        check(
            high["final_check"]["final_source_sha256"] == hashlib.sha256(b"").hexdigest(),
            "no implementation",
        )
        print("No implementation to grade")
    else:
        for k, expected in (("acceptance", 14), ("regression", 157)):
            g = high["grade"][k]
            check(
                g["total"] == expected
                and g["passed"] + g["skipped"] + g["failures"] + g["errors"] == expected,
                "checks " + k,
            )
            check(len(g["failed_cases"]) == g["failures"], "failed tests")
            print(k, g["passed"], "/", expected)
        if "batch" in high:
            batch = high["batch"]
            check(
                sum(r["statements"] for r in batch["statement_sizes"]) == batch["writes"],
                "statements",
            )
            check(
                sum(r["rows_per_statement"] * r["statements"] for r in batch["statement_sizes"])
                == batch["rows"]
                == 200,
                "rows",
            )
            print("Statements across 200 mixed rows", batch["writes"])
        if "writes" in high:
            w = high["writes"]
            check(len(w["probes"]) == 104 and len(w["revisions"]) == 7, "write checks")
            nums = [sum(v[k] for v in w["probes"].values()) for k in ("payload", "trace")]
            nums.append(sum(v["payload_ok"] and not v["bad_revisions"] for v in w["revisions"]))
            check(high["writes_exit"] == int(nums != [104, 104, 7]), "write checks exit")
            check(nums == [82, 28, 4], "observed results")
            check(
                sum(r["writes"] > r["expected"] for r in w["probes"].values()) == 55, "extra writes"
            )
            check(
                sum(r["payload"] and not r["trace"] for r in w["probes"].values()) == 54,
                "right result with wrong trace",
            )
            print("Payload, trace, revisions", nums)
        check(
            high["grade"]["acceptance"]["passed"] == 14
            and high["grade"]["regression"]["passed"] == 157,
            "suites",
        )
        author = high["author_tests"]
        check(
            author["test_functions"] == 7
            and author["candidate"]["passed"] == author["base"]["total"] == 14
            and author["base"]["failures"] == 4,
            "added checks",
        )
        check(high["order"] == {"same_key": False, "integer_affinity": False}, "ordering probes")
        for key, example in high["order_examples"].items():
            check(
                example["sequential"]["updates"] == [[1, 1, 0], [1, 2, 2], [1, 3, 2]]
                and example["bulk"]["updates"] == [[1, 1, 0], [1, 3, 0], [1, 2, 2]],
                key,
            )
            for record in example.values():
                check(record["final"] == [record["updates"][-1]], "final row")
        check(
            high["batch"]["statement_sizes"] == [{"statements": 2, "rows_per_statement": 100}],
            "bulk grouping",
        )


if __name__ == "__main__":
    compare()
