"""Audit the anonymous counters and redo the sampler calculation with the Python standard library."""

import json
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "neutral", "trained")


def read(name):
    return json.loads((HERE / (name + ".json")).read_text())


def check(ok, where):
    if not ok:
        raise ValueError(where)


def probabilities(arm, summary):
    data = read("copy")[arm]
    check(data["estimated_min_distance_to_top_p"] > 0.00001, "top-p rounding")
    records = data["alternative_positions"]
    check(len({r["copy_position"] for r in records}) == len(records), "duplicate position")
    check(all(0 <= r["copy_position"] < 248 for r in records), "copy position")
    histogram = Counter({1: 248 - len(records)})
    probs = {0.2: 1.0, 1.0: 1.0}
    for r in records:
        # All 248 target tokens ranked first. Unlisted steps have one survivor.
        a = r["relative_scores"]
        check(len(a) == 20 and a[0] == 0 and a == sorted(a, reverse=True), "top-20 gap order")
        check(all(math.isfinite(gap) for gap in a), "nonfinite gap")
        weights = list(map(math.exp, a))
        n = next(i for i in range(1, 21) if sum(weights[:i]) >= 0.95 * sum(weights))
        check(n > 1, "unexpected singleton")
        histogram[n] += 1
        for temp in probs:
            probs[temp] /= sum(math.exp(gap / temp) for gap in a[:n])
    check(histogram == {int(k): n for k, n in data["candidate_counts"].items()}, "shortlist sizes")
    check(histogram[1] == summary["sole"], "singleton counts")
    check(abs(math.log10(probs[0.2]) - summary["log10p_sum"]) < 1e-6, "path probability")
    return probs


def summarize(arm, bands):
    sub = [b[arm] for b in bands]
    return {
        "n": sum(b["end"] - b["begin"] for b in bands),
        "excluded": [i for b in sub for i in b["excluded"]],
        "close": [q for b in sub for q in b["close"]],
        "top": sum(b["top"] for b in sub),
        "close_top": sum(b["close_top"] for b in sub),
        "sole": sum(b["sole"] for b in sub),
        "log10p_sum": sum(b["log10p_sum"] or 0 for b in sub)
        if all(b["log10p_sum"] is not None for b in sub)
        else None,
    }


def history():
    data = read("context")
    check(data["retained"], "previous failed response missing")
    check(data["first_prompt"] + data["first_total"] <= data["later_prompt"], "retained length")
    starts = []
    for key in ("first", "later"):
        d = data[key]
        check(d["at"] + d["period"] + d["matched"] <= data[key + "_total"], "span exceeds part")
        starts.append(data[key + "_prompt"] + d["at"] + d["period"])
    check(starts == [32776, 55914], "absolute copy starts")
    for record in data["overlaps"]:
        check(
            record["total"] == starts[1] - data["later_prompt"] - record["width"] + 1,
            "window count",
        )
        check(
            record["reply_only_vs_original"]
            <= record["prior_reply"]
            <= record["new_prompt"]
            <= record["total"],
            "overlap",
        )
        check(
            record["prior_reply"] - record["reply_only_vs_original"] <= record["original_prompt"],
            "intersection",
        )
    print("Copy starts, zero-based", starts)
    print("64-token matches", next(r for r in data["overlaps"] if r["width"] == 64))
    # In a checkout the source report also has the original request receipts.
    receipt = HERE.parent / "low" / "requests.jsonl"
    if receipt.is_file():
        source = {r["n"]: r for r in map(json.loads, receipt.read_text().splitlines())}
        check(
            all(source[int(k)]["requestId"] == sha for k, sha in data["hashes"].items()),
            "request identity",
        )
        req = source[11]
        first, second = req["segments"]
        check(
            first["cached"] == 7450 and first["prompt"] == 26844 and first["fresh"] == 19394,
            "observed cache hit",
        )
        check(
            req["finish"] == "tool_calls"
            and req["reasoning"] == 24593
            and first["output"] == 24576
            and second["output"] == 89
            and second["prompt"] - first["prompt"] - first["output"] == 18,
            "server intervention",
        )
        check(
            req["settings"]["reasoning_effort"] == "low"
            and req["settings"]["temperature"] == 0.2
            and req["settings"]["top_p"] == 0.95
            and req["settings"]["top_k"] == 20,
            "sampler configuration",
        )


def replay():
    copy = read("copy")
    steps = {a: {row["copy_position"] for row in copy[a]["alternative_positions"]} for a in ARMS}
    check(steps["stock"] == steps["neutral"], "neutral choices")
    check(
        len(steps["stock"] & steps["trained"]) == 7
        and steps["stock"] - steps["trained"] == {15}
        and steps["trained"] - steps["stock"] == {233},
        "conditional branches",
    )
    controls = read("controls")
    hashes = controls["rows_sha256"]
    check(hashes["aligned_stock"] == hashes["aligned_neutral"], "neutral check")
    check(hashes["onset_stock"] == hashes["onset_neutral"], "neutral late check")
    check(hashes["aligned_trained"] == hashes["history_trained"], "cache history")
    for r in controls["identity"]:
        check(r[-2:] == [0, 0], "record equality")
    for arm in ARMS:
        run = controls["profiles"]["aligned_" + arm]
        check(
            (run["input"], run["reused"], run["forced"], run["drafts_offered"])
            == (26844, 7450, 6180, 0),
            "matched run",
        )
    check(controls["profiles"]["history_trained"]["reused"] == 19738, "alternative cache")
    bands = read("bands")
    start = 0
    for b in bands:
        check(b["begin"] == start and b["end"] > start, "gaps or overlapping bands")
        check(b["stock"] == b["neutral"], "neutral counters")
        for arm in ARMS:
            row = b[arm]
            check(0 <= row["sole"] <= row["top"] <= b["end"] - start, "hit counts")
            check(all(start <= i < b["end"] for i in row["excluded"]), "miss outside interval")
            check(
                all(start <= i < b["end"] and 0 <= p <= 1 for i, p in row["close"]),
                "close outside interval",
            )
        start = b["end"]
    check(start == 6180 and sum(b["top_changed"] for b in bands) == 276, "coverage")
    for arm in ARMS:
        total = summarize(arm, bands)
        copying = summarize(arm, [b for b in bands if b["begin"] >= 5932])
        check(copying["n"] == copying["top"] == 248, "copying positions")
        check(total["close_top"] == 0, "stop opportunity")
        probs = probabilities(arm, copying)
        print(
            arm, total["top"], "of", total["n"], "ranked first", len(total["excluded"]), "excluded"
        )
        print("  stop choices", total["close"], "conditional copy estimates", probs)


def branches():
    data = read("branches")
    for arm in ARMS:
        obj = data[arm]
        check(
            (obj["top_p"], obj["top_k"], obj["cap"], obj["input_length"]) == (0.95, 20, 384, 26844),
            "branch settings",
        )
        check(
            obj["exe"] == read("controls")["worker"]
            and obj["adapter"] == read("controls")["adapters"][arm],
            "branch build",
        )
        for temp in [0.2] if arm == "neutral" else [0.2, 1.0]:
            rows = [r for r in obj["pairs"] if r["temp"] == temp]
            check([r["seed"] for r in rows] == [1, 2, 3, 4], "seed pairing")
            if arm == "trained" and temp == 0.2:
                keys = (
                    "initial_match",
                    "sample_offset",
                    "reply_offset",
                    "longest_in_reply",
                    "longest_in_input",
                )
                check(
                    tuple(rows[0][q] for q in keys) == (17, 60, 64, 324, 18),
                    "return after taking a different route",
                )
            for r in rows:
                check(r["n"] == 384 and 0 <= r["initial_match"] <= r["n"], "length")
                check(
                    r["reused"] == (7450 if temp == 0.2 and r["seed"] == 1 else 26840),
                    "same cache split per seed",
                )
                check(
                    not r["eos"] and all(r[k] is None for k in ("close", "tool", "tool_end")),
                    "no observed end or tool markers",
                )
                check(
                    all(r[k] is None or 0 <= r[k] < r["n"] for k in ("close", "tool", "tool_end")),
                    "marker bounds",
                )
                complete = (
                    None not in (r["close"], r["tool"], r["tool_end"])
                    and r["close"] < r["tool"] < r["tool_end"]
                )
                check(complete == r["full_tool"], "tool markers")
                check(r["sample_offset"] + r["longest_in_reply"] <= r["n"], "overlap length")
                check(r["reply_offset"] + r["longest_in_reply"] <= 6180, "source length")
                check(
                    max(0, r["longest_in_reply"] - 31)
                    <= r["windows32_shared"]
                    <= max(0, r["n"] - 31),
                    "windows shared",
                )
                check(
                    0 <= r["windows32_excluding_input"] <= r["windows32_shared"],
                    "windows without input",
                )
                check(
                    r["windows32_shared"] - r["windows32_excluding_input"]
                    <= r["windows32_from_input"],
                    "input overlap",
                )
                if arm == "neutral":
                    check(r["same_as_stock"], "free neutral output")
            print(
                "  longest contiguous matches with failed reply",
                [r["longest_in_reply"] for r in rows],
            )
            print(
                arm,
                temp,
                "closed",
                sum(r["close"] is not None for r in rows),
                "complete tool markers",
                sum(r["full_tool"] for r in rows),
                "same output as stock",
                sum(r["same_as_stock"] for r in rows),
            )


def components():
    rows = read("components")
    check(len(rows) == 6, "component controls")
    lookup = {r["disabled"]: r for r in rows}
    nf = {"stock": 0, "neutral": 72, "trained": 0, "mixers": 16, "core_lora": 32, "coda_lora": 24}
    check({k: r["zeroed"] for k, r in lookup.items()} == nf, "component groups")
    check(len({r["adapter"] for r in rows}) == 6, "adapter identities")
    for item in rows:
        k = item["disabled"]
        check(
            item["original_diff"] == 276
            and item["reverted"] + item["retained"] + item["third"] == 276,
            "reversal accounting",
        )
        check(
            item["different_from_stock"] == item["retained"] + item["third"] + item["added"],
            "net differences",
        )
        check(
            item["different_from_trained"] == item["reverted"] + item["third"] + item["added"],
            "changes in the variant",
        )
        check(item["reused"] == 7450 and item["positions"] == 6180, "component alignment")
        if k in ARMS:
            check(
                item["log_sha256"] == read("controls")["rows_sha256"]["aligned_" + k],
                "component control",
            )
        check(0 <= item["top_at_copy"] <= 248, "copy hits")
        excluded = item["excluded_positions"]
        check(
            excluded == sorted(set(excluded)) and all(0 <= i < 6180 for i in excluded),
            "unique exclusions",
        )
        check(sum(i < 5932 for i in excluded) == item["excluded_before_copy"], "exclusion count")
        c = dict(item["choices"])
        check(len(c) == len(item["choices"]) and all(0 <= i < 248 for i in c), "branch positions")
        check(all(0 <= v < 1 for v in c.values()), "branch mass")
        check(abs(math.prod(c.values()) - item["copy_p"]) < 1e-8, "joint probability")
        if k in ARMS:
            if k != "neutral":
                expected_pct = [50.99, 73.79, 89.26] if k == "stock" else [100.0, 99.98, 80.89]
                check(
                    [round(c.get(i, 1) * 100, 2) for i in [15, 34, 45]] == expected_pct,
                    "individual copy steps",
                )
                check(all(v > 0.998 for i, v in c.items() if i not in (15, 34, 45)), "other steps")
            b = [v for v in read("bands") if v["begin"] >= 5932]
            expected = 10 ** summarize(k, b)["log10p_sum"]
            check(abs(expected - item["copy_p"]) < 1e-7, "joint probability vs bands")
        print(
            k,
            "excluded before copy",
            item["excluded_before_copy"],
            "top changes vs stock",
            item["different_from_stock"],
            "copy probability",
            item["copy_p"],
        )


if __name__ == "__main__":
    history()
    replay()
    branches()
    components()
