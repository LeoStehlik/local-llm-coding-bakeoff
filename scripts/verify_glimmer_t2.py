"""Recompute the Skeptikal Strata 2026.12.1 results offline using only Python 3.10+."""

import csv
from collections import Counter
import json
from pathlib import Path

from verify_flash_next_r2 import check, read, sha

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results/glimmer-t2"
TASKS = ("upsert", "checks", "review")
NEW = ("quick", "tools", "fresh", "hard")


def rows(key):
    with (DATA / f"{key}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def select(items, **filters):
    return [x for x in items if all(x[k] == v for k, v in filters.items())]


def flag(s):
    return {"True": True, "False": False}[s]


def suite():
    card = read(DATA / "scorecard.json")
    inputs = read(DATA / "inputs.json")["tickets"]
    steps = rows("steps")
    service = rows("t2-service")
    check("service coverage", [int(x["request"]) for x in service], list(range(1, 149)))
    check("main steps", len(steps), 325)
    for task in TASKS:
        ref = inputs[task]
        path = ROOT / "tasks" / ("pr189-review" if task == "review" else task)
        text = (path / "prompt.txt").read_bytes()
        if task == "review":
            check("review helper", sha((path / "review-tests").read_bytes()), ref["helper_sha256"])
        else:
            text = text.strip()
            check(task, ref["base"], read(ROOT / "results/scorecard.json")["tasks"][task]["base"])
        check("prompt", sha(text), ref["prompt_sha256"])
        old = read(ROOT / f"results/glimmer-r6/raw/runs/old5-{task}.json")
        for key in ref:
            check(key, old["spec"][key], ref[key])
        check("R5 mixed worker", old["worker"], card["R5"][task]["worker"])
        check("R5 main", old["stats"]["tokens"], card["R5"][task]["main"])
        check("R5 time", old["seconds"], card["R5"][task]["wall"])
        for arm in ("preview", "T2"):
            a = card[arm][task]
            seq = select(steps, task=task, build=arm)
            check("main coverage", [int(x["step"]) for x in seq], list(range(1, a["calls"] + 1)))
            for key, target in [("fresh", "fresh"), ("cached", "cached"), ("reasoning", "reason")]:
                check(key, sum(int(x[key]) for x in seq), a[target])
            check("output", sum(int(x["output"]) for x in seq) + a["reason"], a["main"])
            times = [float(x["elapsed_s"]) for x in seq]
            check("increasing elapsed time", times, sorted(times))
            check("within last second", 0 <= a["wall"] - times[-1] < 1, True)
            if task != "review":
                g = a["score"]["acceptance"]
                check(task, f"{g['passed']}/{g['total']}", a["result"])
                check("first edit", 0 < a["first"] < a["wall"], True)
        s = card["T2"][task]
        all_calls = select(service, task=task)
        main = sorted((x for x in all_calls if int(x["main_step"])), key=lambda x: int(x["main_step"]))
        for x, y in zip(main, select(steps, task=task, build="T2"), strict=True):
            for k, j in (("main_step", "step"), ("fresh", "fresh"), ("cached", "cached"), ("reasoning", "reasoning")):
                check(k, x[k], y[j])
            check("completion", int(x["generated"]), int(y["output"]) + int(y["reasoning"]))
        for calls, prefix in ((main, ""), (all_calls, "all_")):
            check("call count", len(calls), s["calls"] + (s["extra_calls"] if prefix else 0))
            check("tokens", sum(int(x["generated"]) for x in calls), s["all_tokens" if prefix else "main"])
            for part in ("prefill", "decode"):
                value = sum(float(x[part + "_ms"]) for x in calls) / 1000
                check("service time", round(value, 4), s[prefix + part])
    for arm, rec in card.items():
        for key, tasks in (("coding", TASKS[:2]), ("suite", TASKS)):
            s = rec[key]
            for i in ("wall", "main", "reason", "fresh", "cached", "all_tokens", "prefill", "decode",
                      "calls", "tools", "compactions", "extra_calls", "all_prefill", "all_decode"):
                check(i, round(sum(rec[t][i] for t in tasks), 4), s[i])
            check("weighted rate", round(s["main"] / s["decode"], 2), s["rate"])
            check("wall balance", round(s["prefill"] + s["decode"] + s["rest"], 4), s["wall"])
        print(arm, s["main"], "tokens,", s["wall"], "seconds,", s["rate"], "decode tok/s")
    a, b = [card[k]["suite"] for k in ("preview", "T2")]
    check("tokens saved", a["main"] - b["main"], 17078)
    check("seconds saved", round(a["wall"] - b["wall"], 3), 355.246)
    print("Seconds saved", {k: round(a[k] - b[k], 3) for k in ("prefill", "decode", "rest")})
    probes = read(DATA / "writes.json")
    for arm, hits, revisions, writes in (("preview", 104, 7, 200), ("T2", 52, 4, 2)):
        p = probes[arm]
        check("payload", sum(v["payload"] for v in p["probes"].values()), 104)
        check("trace", sum(v["trace"] for v in p["probes"].values()), hits)
        check("revision", sum(not x["bad_revisions"] and x["payload_ok"] for x in p["revisions"]), revisions)
        check("statements", p["shape"]["two_runs"]["writes"], writes)
    check("retry", probes["T2"]["six"]["tiny-6-6"]["observed_ids"], [0, 0, 1, 2, 3, 4, 5, 5])
    controls = read(DATA / "review-controls.json")
    check("independent case outcomes", len(select(controls, run="independent")), 2)
    a, b = select(controls, run="independent")
    check("different commits", a["revision"] != b["revision"], True)
    check("same tests", a["suite_sha256"], b["suite_sha256"])
    check("same outcomes", a["cases"], b["cases"])
    check("blocked", [card[k]["review"]["result"] for k in card], ["Block"] * 3)


def short_answers():
    cases = rows("short")
    summaries = read(DATA / "short.json")
    check("short records", len(cases), 720)
    check("uncached", {x["reused"] for x in cases}, {"0"})
    results = {}
    for key, mode, seeds in (("immediate72", "direct", {"2026122701"}),
                             ("xhigh72", "xhigh", {"2026122701"}),
                             ("immediate144", "direct", {"2026122701", "2026122702"})):
        expected = summaries[key]
        for arm in ("stock", "local150"):
            sample = [x for x in select(cases, mode=mode, arm=arm) if x["seed"] in seeds]
            values = dict(n=len(sample), passed=sum(flag(x["correct"]) for x in sample),
                          tokens=sum(int(x["tokens"]) for x in sample),
                          wall=round(sum(float(x["wall_s"]) for x in sample), 3),
                          prefill=round(sum(float(x["prompt_ms"]) for x in sample) / 1000, 4),
                          decode=round(sum(float(x["decode_ms"]) for x in sample) / 1000, 4))
            check(key, values, expected[arm])
            print(key, arm, values)
            results[key, arm] = {r["seed"] + "/" + r["name"]: r for r in sample}
        a, b = (results[key, arm] for arm in ("stock", "local150"))
        check("unique pairs", len(a), len(sample))
        check("identity", {k: v["prompt_sha256"] for k, v in a.items()},
              {k: v["prompt_sha256"] for k, v in b.items()})
        for left, right, label in ((a, b, "gains"), (b, a, "losses")):
            diff = [k for k in a if flag(right[k]["correct"]) and not flag(left[k]["correct"])]
            check(label, sorted(diff), sorted(expected[label]))
        check("faster", sum(float(b[k]["wall_s"]) < float(a[k]["wall_s"]) for k in a), expected["faster"])
    a, b = results["xhigh72", "stock"], results["immediate72", "local150"]
    check("cross-mode tasks", set(a), set(b))
    check("cross-mode wins", sum(float(b[k]["wall_s"]) < float(a[k]["wall_s"]) for k in a), 63)
    check("different modes", round(summaries["xhigh72"]["stock"]["wall"] -
                                    summaries["immediate72"]["local150"]["wall"], 3), 43.979)


def training():
    direct = rows("direct-42")
    keys = {x["name"]: x["prompt_sha256"] for x in select(direct, arm="stock")}
    check("distinct questions", len(keys), 42)
    for arm, expected in zip(("stock", "local150", "A225", "C225", "B900"), (33, 33, 34, 35, 38), strict=True):
        group = select(direct, arm=arm)
        check("42 questions", len(group), 42)
        check("42 prompt hashes", {x["name"]: x["prompt_sha256"] for x in group}, keys)
        check("42 grade", sum(flag(x["passed"]) for x in group), expected)
        print(arm, f"{expected}/42", sum(int(x["tokens"]) for x in group), "tokens",
              round(sum(float(x["wall_s"]) for x in group), 2), "seconds")
    cells = [x for x in rows("answers-225") if x["group"] in NEW]
    check("crossed prompt hashes", {x["name"]: x["prompt_sha256"] for x in cells}, keys)
    for arm in ("stock", "A225", "C225"):
        for record in select(direct, arm=arm):
            x, = select(cells, name=record["name"])
            for i, j in (("exact", "passed"), ("tokens", "tokens"), ("sha256", "sha256")):
                check("matched native", x[arm + "-native-" + i], record[j])
    correct = {}
    for arm in ("A225", "C225"):
        for mode in ("bf", "native"):
            correct[arm, mode] = {x["name"] for x in cells if flag(x[f"{arm}-{mode}-exact"])}
    check("four scores", list(map(len, correct.values())), [37, 34, 38, 35])
    ab, an, cb, cn = correct.values()
    check("A deployment losses", len(ab - an), 3)
    check("rescued", len((ab - an) & cn), 2)
    check("additional losses", len(an - cn), 2)
    check("interaction", (len(cn) - len(an)) - (len(cb) - len(ab)), 0)
    for n, changes in (("150", (258, 229)), ("225", (250, 241))):
        answers = rows("answers-" + n)
        check("design size", len(answers), 206 if n == "225" else 84)
        if n == "150":
            archive = select(answers, group="r52-direct")
            a, c = [{x["name"] for x in archive if flag(x[arm + "-native-exact"])} for arm in ("A150", "C150")]
            check("same 67 at 150", a, c)
            check("archive", len(a), 67)
        margin = rows("margins-" + n)
        for arm, expected in zip("AC", changes, strict=True):
            part = select(margin, arm=arm)
            content = select(part, eos="False")
            check("paired positions", (len(part), len(content)), (5234, 5130))
            flips = [x for x in content if x["change"] != "same"]
            check("changed leader", len(flips), expected)
            if n == "225":
                counts = Counter(x["change"] for x in flips)
                check("leader changes", [counts[k] for k in ("reversed", "promoted", "outside")],
                      [174, 19, 57] if arm == "A" else [170, 18, 53])
                check("close decisions", sum(float(x["before_gap"]) <= 0.5 for x in flips),
                      216 if arm == "A" else 203)
                x, = select(content, example="throughput", group="quick")
                check("same rival", (x["target"], x["before_other"], x["after_other"]), ("46801", "51863", "51863"))
                check("signed margin", [round(float(x[p + "_margin"]), 3) for p in ("before", "after")],
                      [0.139, -0.880] if arm == "A" else [0.275, 0.722])
    print("Both checkpoints verified. Two recoveries, two new losses at update 225.")


def recovery():
    trials = rows("direct-repairs")
    http = read(DATA / "http-repairs.json")
    first = http["stock_first"]
    keys = {x["name"]: x["input_hash"] for x in first}
    check("stock HTTP", sum(x["passed"] for x in first), 17)
    check("partial pass", [x["name"] for x in first if not x["passed"] and x["right"] == 60], ["grouped-moves"])
    check("room", {x["intervention"] for x in first}, {"answer_room"})
    for arm, passed, generated in (("stock", 1, 49126), ("local150", 5, 46875), ("B900", 4, 47672)):
        seq = select(trials, arm=arm)
        check("direct repairs", (len(seq), sum(flag(x["complete_success"]) for x in seq)), (24, passed))
        check("generated", sum(int(x["tokens"]) for x in seq), generated)
        check("first inputs", {x["name"]: x["input_hash"] for x in seq}, keys)
    eligible = {x["name"] for x in first if x["visible"] and x["public_failure"]}
    retries = http["retries"]
    hashes = {x["name"]: x["input_hash"] for x in select(retries, arm="stock")}
    check("eligible", set(hashes), eligible)
    for arm in ("stock", "local150", "A225", "B900"):
        seq = select(retries, arm=arm)
        check("retry count", len(seq), 6)
        check("same evidence", {x["name"]: x["input_hash"] for x in seq}, hashes)
        fixed = {x["name"] for x in seq if x["passed"]}
        check("recovery", fixed, {"credit-expiry", "capped-allocation"} | ({"settlement"} if arm != "stock" else set()))
        sampled = sum(x["first_sampled"] + x["final_sampled"] for x in seq)
        delivered = sum(x["output_count"] for x in seq)
        check("reservations", delivered, sampled + sum(x["inserted"] - x["unused"] for x in seq))
        print(arm, "retry", len(fixed), "of 6,", round(sum(x["wall_s"] for x in seq), 3),
              "seconds,", delivered, "output IDs,", sampled, "sampled IDs")


if __name__ == "__main__":
    suite()
    short_answers()
    training()
    recovery()
