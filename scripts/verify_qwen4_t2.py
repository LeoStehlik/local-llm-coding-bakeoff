"""Recalculate the comparisons without a GPU, network or model weights."""

import collections
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "results/qwen4-t2-2026-12-29"


def check(ok, where):
    if not ok:
        raise ValueError(where)


def read(path):
    return json.loads((HERE / path).read_text(encoding="utf-8"))


def rows(path):
    return list(map(json.loads, (HERE / path).read_text(encoding="utf-8").splitlines()))


def ticket_arm(ident, mode):
    receipt = read(f"ticket/{mode}.json")
    calls = rows(f"ticket/{mode}-requests.jsonl")
    who, stats = receipt["identity"], receipt["stats"]
    loop = mode == "two"
    cfg = who["params"]
    check(who["binary"] == ident["binary"] and who["mode"] == receipt["mode"] == mode, "ticket arm")
    check(who["adapter"] == (ident["adapter"] if loop else None) and who["mtp"] != loop, "sidecars")
    check(
        cfg["spec"] == ("2" if loop else "3") and cfg["loop-passes"] == ("2" if loop else None),
        "draft depth",
    )
    check(
        cfg["prefill"] == "4096" and cfg["max-context"] == "262144" and cfg["kv"] == "int8",
        "served context",
    )
    check(stats["ended"] == stats["requests"] == len(calls) > 0, "missing relay records")
    fields = {
        "temperature": 0.2,
        "top_p": 0.95,
        "top_k": 20,
        "reasoning_effort": "xhigh",
        "min_p": 0,
        "repeat_penalty": 1,
        "presence_penalty": 0,
    }
    acc = collections.Counter()
    schema = collections.Counter()
    slices = []
    for ix, r in enumerate(calls, 1):
        where = f"{mode} / {ix}"
        check(r["n"] == ix and r["status"] == 200 and len(r["requestId"]) == 64, where)
        check(all(r["settings"].get(k) == v for k, v in fields.items()), "sampling " + where)
        if r["tools"]:
            schema[r["templateHash"]] += 1
        seg = r["segments"]
        check(
            seg
            and all(
                z["fresh"] + z["cached"] + z.get("unread", 0) == z["prompt"]
                and (
                    not z.get("unread", 0)
                    or (r["cancelled"] and z["unread"] > 0 and z["output"] == 0)
                )
                and 0 <= z["accepted"] <= z["offered"]
                for z in seg
            ),
            "worker " + where,
        )
        slices.extend(seg)
        check(
            r["server_count"]
            == sum(z["output"] for z in seg) + (len(seg) - 1) * 18 + r["difference"],
            "server " + where,
        )
        check(r["difference"] == 0 or r["cancelled"] and r["difference"] == -1, "interrupted token")
        acc["server_tokens"] += r["server_count"]
        acc["server_stops"] += r["cancelled"]
        acc["completed"] += bool(r["done"])
        acc["wraps"] += len(seg) - 1
        if r["completion"] is None:
            acc["unknown_usage"] += 1
            check(
                r["cancelled"] and not r["timings"] and r["reasoning"] is None, "missing " + where
            )
            continue
        acc["timed"] += 1
        t = r["timings"]
        check(r["completion"] == t["predicted_n"] == r["server_count"], "token count " + where)
        check(
            r["total"] == r["completion"] + r["prompt"] and 0 <= r["reasoning"] <= r["completion"],
            "accounting " + where,
        )
        check(
            r["prompt"] == t["prompt_n"] + t["cache_n"] and r["reused"] == t["cache_n"],
            "reuse " + where,
        )
        check(
            r["prompt"] == seg[0]["prompt"] and t["prompt_n"] == seg[0]["fresh"], "prompt " + where
        )
        acc["relay_reasoning"] += r["reasoning"]
        acc["relay_tokens"] += r["completion"]
        for k in (
            "predicted_n",
            "prompt_n",
            "cache_n",
            "draft_n",
            "draft_n_accepted",
            "prompt_ms",
            "predicted_ms",
        ):
            acc[k] += t.get(k, 0)
    check(all(stats[k] == round(v, 4) for k, v in acc.items()), "relay totals")
    check(
        stats["unknown_usage"] + stats["timed"] == len(calls)
        and stats["tool_schema"] == dict(schema),
        "coverage",
    )
    totals = {k: sum(r.get(k, 0) for r in slices) for k in set().union(*slices)}
    check(totals == stats["worker"] and (totals["offered"] == 0) == loop, "native totals")
    check(
        stats["server_tokens"]
        == stats["relay_tokens"] + sum(r["server_count"] for r in calls if r["completion"] is None),
        "interrupt",
    )
    tests = receipt["panels"]
    check(all(isinstance(y, bool) for x in tests.values() for y in x.values()), "UI check values")
    scores = [sum(tests[n].values()) for n in ("visual-frozen-1440", "visual-frozen-375")]
    check(
        all(len(tests[n]) == 12 for n in ("visual-frozen-1440", "visual-frozen-375")),
        "visual coverage",
    )
    print(
        "Picker",
        mode,
        "wall",
        stats["wall"],
        "first edit",
        stats["first_edit"],
        "worker tokens",
        totals["output"],
        "HTTP",
        stats["server_tokens"],
        "desktop and mobile",
        scores,
        "typecheck rc",
        receipt["status"]["types-candidate"],
    )
    return receipt, calls


def ticket(ident):
    f = read("ticket/fixture.json")
    original = f["baseline"]
    fixture = original["identity"]
    check(fixture["tree"] == "216e7b784c007fecb9e3a210d5f0cd911ad7c88e", "fixture")
    check(
        fixture["opencode"] == "e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f",
        "opencode",
    )
    check(
        fixture["config"] == "116ec856808d9b78eabf7b6e724086abedddfdd896c05945a9436648eee97794",
        "profile",
    )
    check(
        fixture["selection"] == "36362cfb1ff5f2c8f11fee0ef16a6a6e87970350f97fb435d8e85f80d7dfdcd3",
        "ticket",
    )
    check(original["tsc"]["status"] == 0 and not original["tsc"]["types"], "tsc baseline")
    a, p = ticket_arm(ident, "two")
    b, q = ticket_arm(ident, "stock-mtp")
    for receipt in (a, b):
        mode = receipt["mode"]
        c = f[mode]
        check(
            c["measured"] == receipt["attempt"]
            and fixture["selection"] == receipt["hashes"]["ticket.txt"],
            "fixture and run",
        )
        check(c["execution"]["end"] - c["execution"]["start"] == receipt["stats"]["wall"], "clock")
        check(receipt["status"]["types-candidate"] == c["tsc"]["status"], "tsc")
        if receipt["status"]["lint-candidate"] == 2:
            check(c["lint_log"] == original["lint_log"], "lint failure differed")
    check(f["two"]["execution"]["end"] <= f["stock-mtp"]["execution"]["start"], "concurrent jobs")
    for k in (
        "run.sh",
        "ticket.txt",
        "onscreen.cjs",
        "judge.cjs",
        "relay.cjs",
        "behavior.cjs",
        "cross.cjs",
        "verify.sh",
    ):
        check(a["hashes"][k] == b["hashes"][k], "different picker fixture " + k)
    check(
        p[0]["requestId"] == q[0]["requestId"] and p[1]["requestId"] == q[1]["requestId"],
        "opening requests",
    )
    check(a["stats"]["tool_schema"].keys() == b["stats"]["tool_schema"].keys(), "tool schema")
    check(
        a["panels"].keys() == b["panels"].keys()
        and all(a["panels"][k].keys() == b["panels"][k].keys() for k in a["panels"]),
        "test parity",
    )
    for k in ("cross-original-ui", "cross-start", "cross-reference", "cross-new-ui"):
        check(a["panels"][k] == b["panels"][k], "browser control " + k)


def low(ident):
    h = read("low/historical.json")
    old = h["r2"]
    check(old["settings"]["reasoning_effort"] == "low", "reference effort")
    check((h["older"]["passes"], h["older"]["kv"]) == (2, "int8"), "old quant")
    check(h["base"] == "8c3da23ae856055a67bb5325364e52fde8074ec4", "ticket revision")
    calls = old["calls"]
    check(len(calls) == 54 and sum(r["fresh"] for r in calls) == 49158, "R2 trace")
    check(sum(r["output"] + r["reasoning"] for r in calls) == 79280, "R2 tokens")
    check(
        sum(r["fresh"] for r in calls[:9]) == 21943
        and sum(r["cached"] for r in calls[:9]) == 91991,
        "R2 early reads",
    )
    for key in ("talus_native_original", "talus_native_repeat"):
        check(
            h[key]["accepted"] == h[key]["total"] == 14 and not h[key]["timed_out"], "native Talus"
        )
    check(
        h["strata_native_repeat"]["stats"]["timed_out"]
        and h["strata_native_repeat"]["score"] == 14,
        "corrected Strata",
    )
    u = read("low/upsert.json")
    a = rows("low/requests.jsonl")
    check(
        len(a) == u["requests_started"] and a[0]["finish"] == "stop", "low requests including title"
    )
    check(
        u["identity"]["mode"] == "two"
        and not u["identity"]["mtp"]
        and u["identity"]["params"]["loop-passes"] == "2",
        "two passes",
    )
    check(all(u["identity"][k] == ident[k] for k in ("adapter", "binary")), "worker hashes")
    check(
        u["run"]["base"] == h["base"]
        and u["raw"]["prompt_sha256_sent"] == h["prompt_sha256"] == u["run"]["prompt_sha256"],
        "same problem",
    )
    check(
        u["request_limit_seconds"] == 1500
        and u["raw"]["task"] == "upsert"
        and u["raw"]["exit"] in (0, 124),
        "attempt cap",
    )
    check(u["raw"]["timed_out"] == (u["raw"]["exit"] == 124), "completion")
    check(u["run"]["opencode_version"] == "2.6.7", "client")
    for i, r in enumerate(a, 1):
        check(i == r["n"] and r["settings"]["reasoning_effort"] == "low", "reasoning effort")
        check(
            r["target"] == u["identity"]["model"] and r["originalEffort"] in (None, "low"), "target"
        )
        check(r["status"] == 200 or r["cancelled"], "calls")
        for v in r["segments"]:
            check(
                v["fresh"] + v["cached"] + v.get("unread", 0) == v["prompt"]
                and v["accepted"] == v["offered"] == 0,
                "read accounting",
            )
        check(
            sum(v["output"] for v in r["segments"])
            + 18 * (len(r["segments"]) - 1)
            + r["difference"]
            == r["server_count"],
            "budget boundary",
        )
    check(
        sum(r["prompt"] - r["reused"] for r in a[1:10]) == 84292
        and sum(r["reused"] for r in a[1:10]) == 51408,
        "initial traffic",
    )
    for key, reqs in [("all", a), ("job", a[1:])]:
        z = u[key]
        ss = [s for r in reqs for s in r["segments"]]
        check(z["wraps"] == len(ss) - len(reqs) and z["http_turns"] == len(reqs), "extra segments")
        check(z["incomplete"] == sum(r["completion"] is None for r in reqs), "unreported")
        check(z["reported"] == sum(r["completion"] or 0 for r in reqs), "client total")
        check(z["reasoning"] == sum(r["reasoning"] or 0 for r in reqs), "reported reasoning")
        for metric, val in z["native"].items():
            check(sum(s.get(metric, 0) for s in ss) == val, "native " + metric)
    for item in u["long_spans"]:
        for k in (16, 64):
            r = item[str(k)]
            check(
                r["windows"] == item["units"] - k + 1
                and 0 <= r["duplicate"] < r["windows"]
                and 0 < r["max_count"] <= r["duplicate"] + 1,
                "repetition counts",
            )
    if u["grade"] is not None:
        check(u["patch_bytes"] > 0, "nonempty submission")
        for group, n in (("acceptance", 14), ("regression", 157)):
            g = u["grade"][group]
            check(g["total"] == n and 0 <= g["passed"] <= n, "grade " + group)
    elif not u["patch_bytes"]:
        check(u["run"]["patch_sha256"] == hashlib.sha256(b"").hexdigest(), "empty patch")
    print("Two-pass low, excluding title", u["job"], "grade", u["grade"])
    for who, n, t1, t2 in (("stock-mtp", 82, 417.93, 145.71), ("two", 29, 223.86, 126.25)):
        r = [
            x
            for x in rows("ticket/" + who + "-requests.jsonl")
            if x["finish"] == "tool_calls"
            and x["completion"] is not None
            and x["completion"] <= 256
        ]
        check(len(r) == n, "short tool calls")
        for t, k in ((t1, "read_ms"), (t2, "decode_ms")):
            check(
                abs(sum(s[k] for x in r for s in x["segments"]) / 1000 - t) <= 0.0051,
                "short call " + k,
            )

    periods = read("low/repeats.json")
    for spans in periods.values():
        for span in spans:
            for field, n in (("ids", 64), ("chars", 128)):
                s = span[field]
                if not s:
                    continue
                check(
                    s["windows"] == s["count"] + 1 - n and 0 <= s["repeat_windows"] < s["windows"],
                    "window count",
                )
                t = s["tandem"]
                if t is not None:
                    check(
                        t["period"] >= n
                        and t["matched"] >= t["period"]
                        and t["span"] == t["matched"] + t["period"],
                        "adjacent period",
                    )
                    check(
                        t["whole"] == t["span"] // t["period"]
                        and t["offset"] + t["span"] <= s["count"],
                        "whole repeats",
                    )
                    check(s["repeat_windows"] >= t["matched"] - n + 1, "matching window bound")

    def sizes(key, field="ids"):
        return [
            (t["period"], t["whole"], t["matched"])
            for part in periods[key]
            if part[field] and (t := part[field]["tandem"])
        ]

    for target in (
        "sqlite-talus-05",
        "sqlite-talus-06",
        "sqlite-talus-mtp",
        "sqlite-talus-strata",
        "sqlite-r2-low",
        "sqlite-r2-xhigh",
        "sqlite-strata-06",
        "sqlite-strata-seeded",
        "picker-stock-xhigh",
    ):
        check(len(periods[target]) > 0 and not sizes(target), "archived repeat check " + target)
    check(sizes("sqlite-strata-05") == [(406, 36, 14345)], "earlier Q4 loop")
    check(
        (2174, 9, 18644) in sizes("sqlite-two-low")
        and (10128, 9, 86715) in sizes("sqlite-two-low", "chars"),
        "current Q8 loop",
    )
    check(sum(v[2] for v in sizes("picker-two-xhigh")) == 49534, "prior xhigh cycles")
    print("Exact repeats on low", sizes("sqlite-two-low"), "and xhigh", sizes("picker-two-xhigh"))
    check(sizes("sqlite-two-low") == [(2174, 9, 18644), (2175, 6, 12913)], "both low cycles")
    check((10158, 6, 60344) in sizes("sqlite-two-low", "chars"), "second character period")
    check(
        u["patch_bytes"] == 0
        and u["run"]["charged_s"] == 1500
        and u["stats"]["tool_actions"] == 11,
        "low handoff",
    )
    workload = u["job"]["native"]
    check(
        workload["output"] == 42439
        and workload["read_ms"] == 155780
        and workload["decode_ms"] == 1336904,
        "low cost",
    )
    check(
        a[-1]["cancelled"]
        and a[-1]["segments"][0]["output"] == 16953
        and a[-1]["difference"] == -2,
        "cutoff",
    )
    rep = sizes("sqlite-two-low")
    total = sum(x[2] for x in rep)
    cost = sum(
        n[2] * v["decode_ms"] / v["output"] / 1000
        for n, v in zip(rep, (a[10]["segments"][0], a[12]["segments"][0]), strict=True)
    )
    check(
        round(100 * total / workload["output"], 1) == 74.4 and round(cost) == 994, "repeat fraction"
    )
    overlap = read("low/period-overlap.json")
    check(overlap["64"] == [2128, 2130, 1017] and overlap["512"][-1] == 0, "period overlap")
    print(
        "Repeat continuations",
        total,
        "of",
        workload["output"],
        "worker tokens, about",
        round(cost),
        "seconds",
    )


if __name__ == "__main__":
    ident = read("identities.json")
    ticket(ident)
    low(ident)
    print("Picker and SQLite counters agree.")
