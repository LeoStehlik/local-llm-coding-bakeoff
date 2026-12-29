"""Check the high-run links and recalculate the free and fixed-prefix results offline."""

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ARMS = ("full", "sparse", "mix", "sparse_mix", "stock")
BRANCHES = ("27-entry", "27-repeat", "30-entry", "30-repeat")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def load(name):
    return json.loads((HERE / name).read_text())


def digest(path):
    return hashlib.sha256((HERE / path).read_bytes()).hexdigest()


def check_design(meta, plan):
    old = load("../high/receipt.json")
    layout = load("../talus/layout.json")
    check(digest("design.json") == "b62c03018cac49f98a82a2158bcc780b815c940ec10f0fd2ced5c720be61b6e6", "plan")
    check(digest("meta.json") == "a03606e7d6da3a55cdc6829a3cd495d51975c5fab6d84cfa41fd7fb1be86cc89", "identities")
    check(meta["worker"] == old["identity"]["binary"], "worker")
    check(meta["arms"]["full"]["sha256"] == old["identity"]["adapter"] == layout["revised"]["sha256"], "adapter")
    layers = layout["titus"]["nonzero_mixer_outputs_by_layer"]
    check(layers == [15, 19, 23, 27] and layout["titus"]["nonzero_lora_output_matrices"] == 0, "Titus")
    for arm, spec in meta["arms"].items():
        keep = layers if arm.startswith("sparse") else list(range(12, 28))
        check(spec["mixers"] == keep and spec["lora"] == (0 if arm.endswith("mix") else 56), arm)
        check(spec["b_zeroed"] == 72 - len(keep) - spec["lora"], arm)
    calls = {str(r["n"]): r for r in old["calls"]}
    loops = [row["ids"]["tandem"] for row in old["repeats"] if row["ids"]["tandem"]]
    check(old["cycle_comparison"]["period"] == 1382 and len(loops) == 2, "cycle")
    for key, info in meta["inputs"].items():
        c = calls[key]
        check(info["request"] == c["requestId"] and info["n"] == c["prompt"], key)
        settings = c["settings"]
        check([settings[k] for k in ("reasoning_effort", "temperature", "top_p", "top_k")] == ["high", .2, .95, 20], key)
        if key in ("27", "30"):
            loop = loops[0 if key == "27" else 1]
            check(info["first"] == loop["offset"] and loop["period"] == 1382, key)
            check(info["second"] == info["first"] + 1382, key)
            check(info["second"] + loop["matched"] == info["repeated_until"], key)
    check(len(plan) == len({row["case"] for row in plan}) == 17, "cases")
    for a in plan:
        r = meta["inputs"][str(a["request"])]
        check(a["prefix"] == a["lead"] + r["n"], a)
        if a["kind"] in ("entry", "repeat"):
            boundary = "first" if a["kind"] == "entry" else "second"
            check(a["lead"] == r[boundary] - 64, a)
            check(a["cap"] == (320 if a["forced"] else 384), a)
        else:
            check(a["prefix_sha256"] == r["tokens"] and a["lead"] == 0, a)


def span(intervals, end):
    size, previous = 0, -1
    for a, b in intervals:
        check(0 <= a < b <= end and a > previous and b - a >= 64, "interval")
        size += b - a
        previous = b
    return size


def check_rows(plan, samples):
    references = {}
    check(set(samples) == set(ARMS), "sample arms")
    for arm, rows in samples.items():
        check(len(rows) == len(plan), arm)
        for a, r in zip(plan, rows):
            key = a["case"]
            check(key == r["case"] and r["fresh"] + r["reused"] == a["prefix"], key)
            check(0 < r["generated"] <= a["cap"] and abs(r["worker_count"] - r["generated"]) <= 1, key)
            check(r["seconds"] * 1000 + 10 >= r["read_ms"] + r["decode_ms"], key)
            check(r.get("forced", False) == a["forced"], key)
            if a["forced"]:
                check(r["generated"] == 320 and references.setdefault(key, r["digest"]) == r["digest"], key)
                continue
            check(span(r["segments"], r["generated"]) == r["matched64"], key)
            check(span(r["echoes"], r["generated"]) == r["from_prefix"], key)
            for x, y in r["echoes"]:
                check(any(i <= x and y <= j for i, j in r["segments"]), key)
            check(r["closed"] == (r["close_offset"] is not None), key)
            if r["schema_valid"]:
                check(r["closed"] and r["markers"] == r["starts"] > 0, key)
            if r["edit_applies"]:
                check(r["schema_valid"] and a["request"] == 29, key)
            check(not r["edit_same"] or r["edit_applies"] and r["edit_same_ast"], key)
            if r["schema_valid"]:
                check(len(r["kinds"]) == r["starts"], key)
            if key.startswith("30-"):
                branch = a["kind"]
                check(r["lead_match"] == 384 and references.setdefault(branch, r["digest"]) == r["digest"], key)


def check_positions():
    scores = defaultdict(list)
    for line in (HERE / "scores.jsonl").read_text().splitlines():
        arm, key, i, hit, logp, mass, margin, close, best_close = json.loads(line)
        check(arm in ARMS and key.endswith("-forced"), key)
        branch = key.removesuffix("-forced")
        score = scores[arm, branch]
        check(branch in BRANCHES and i == len(score), key)
        check(hit in (0, 1) and best_close in (0, 1) and hit + best_close <= 1, key)
        check(math.isfinite(logp) and logp <= 0 and math.isfinite(margin), key)
        check(0 <= mass <= 1 and 0 <= close <= 1 and mass + close <= 1.000000001, key)
        check(margin == 0 or bool(hit) == (margin > 0), key)
        score.append((hit, logp, mass, margin, close, best_close))
    check(len(scores) == 20 and all(len(v) == 320 for v in scores.values()), "fixed-prefix coverage")
    return scores


def summarise(samples, scores):
    results = {}
    for arm in ARMS:
        rows = [r for r in samples[arm] if not r.get("forced")]
        trials = [r for r in rows if "lead_match" in r]
        controls = [r for r in rows if r not in trials]
        check(len(controls) == 5 and len(trials) == 8, "trial count")
        record = {
            "control_calls_valid": sum(r["schema_valid"] for r in controls),
            "controls_applicable": sum(r["edit_applies"] for r in controls),
            "controls_same_file": sum(r["edit_same"] for r in controls),
            "controls_same_ast": sum(r["edit_same_ast"] for r in controls),
            "decode_tps": round(1000 * sum(r["worker_count"] for r in trials) / sum(r["decode_ms"] for r in trials), 2),
            "tokens": sum(r["generated"] for r in trials),
            "cycle": sum(r["matched64"] for r in trials),
            "copied": sum(r["from_prefix"] for r in trials),
            "closed": sum(r["closed"] for r in trials),
            "started_call": sum(r["starts"] > 0 for r in trials),
            "completed": sum(r["schema_valid"] for r in trials),
            "branches": {},
        }
        for branch in BRANCHES:
            scored = scores[arm, branch][64:]
            free = [r for r in trials if r["case"].startswith(branch + "-")]
            check(len(free) == 2 and len(scored) == 256, branch)
            record["branches"][branch] = {
                "copied": [r["from_prefix"] for r in free],
                "cycle": [r["matched64"] for r in free],
                "exact": sum(r["lead_match"] == 384 for r in free),
                "top1": sum(row[0] for row in scored),
                "mean_nll": round(-sum(row[1] for row in scored) / len(scored), 6),
                "max_close": round(max(row[4] for row in scored), 10),
                "close_at_156": scores[arm, branch][156][4],
                "close_top1": sum(row[5] for row in scored),
            }
        results[arm] = record
    return results


def check_choice(scores):
    """Apply top-k, then top-p, then temperature to the anonymised shortlist at the turning point."""
    pivot = load("decision.json")
    check(set(pivot) == set(ARMS), "pivot conditions")
    for arm, pairs in pivot.items():
        check(len(pairs) == 20 and all(a[1] >= b[1] for a, b in zip(pairs, pairs[1:])), "top-k")
        check(all(k in ("copy", "close", "other") for k, _ in pairs), arm)
        total = sum(math.exp(x) for k, x in pairs)
        keep, running = [], 0.0
        for kind, x in pairs:
            keep.append((kind, math.exp((x - pairs[0][1]) / 0.2)))
            running += math.exp(x)
            if running >= 0.95 * total:
                break
        denom = sum(p for _, p in keep)
        measured = scores[arm, "27-repeat"][156]
        for kind, target, first in [("copy", measured[2], measured[0]), ("close", measured[4], measured[5])]:
            fraction = sum(p for k, p in keep if k == kind) / denom
            check(abs(fraction - target) < 1e-9 and first == int(pairs[0][0] == kind), arm)


def check_extra(samples):
    prior = {
        (arm, r["case"]): r
        for arm, rows in samples.items()
        for r in rows
        if "lead_match" in r and r["closed"] and r["generated"] == 384 and r["starts"] > r["markers"]
    }
    completions = load("completions.json")
    check(len(completions) == len(prior), "incomplete-call count")
    for row in completions:
        old = prior.pop((row["arm"], row["case"]))
        check(old["digest"] == row["baseline"] and row["total"] <= 1024, "completion source")
        check(row["exact"] == (row["common"] == 384), "unchanged prefix")
        check(not row["valid"] or row["kinds"], "decoded call")
        if row["total"] == 1024 and not row["eos"]:
            check("longer" in row, "missing edit follow-up")
        if "longer" in row:
            longer = row["longer"]
            check(longer["arm"] == row["arm"] and longer["case"] == row["case"], "same branch")
            check(row["total"] == 1024 and longer["baseline"] == row["digest"], "longer replay")
            check(longer["cap"] == 4096 and 1024 <= longer["total"] <= 4096, "longer limit")
            check(longer["exact"] == (longer["common"] == 1024), "longer prefix")
            if longer["edit_applies"]:
                check(longer["kinds"] == ["edit"] and longer["valid"] and longer["path_exists"], "edit")
                for name in ("syntax_digest", "file_digest"):
                    check(len(bytes.fromhex(longer[name])) == 32, name)
    check(not prior, "unreplayed calls")
    history = load("history.json")
    encoded = (json.dumps(history["design"], indent=2, sort_keys=True) + "\n").encode()
    check(hashlib.sha256(encoded).hexdigest() == "f70e14a4ecfe39102cb2f9b63c580dffc79e7165597d884d340af6d630c569bc", "history plan")
    expected = {"all": 5, "one": 1, "none": 0}
    seen = set()
    compact, fragments = set(), set()
    for r in history["results"]:
        name, seed = r["name"], r["seed"]
        conf = history["design"][name]
        seen.add((name, seed))
        fragments.add(r["fragment_digest"])
        if name != "all":
            compact.add(r["sha256"])
        check(r["from_prefix"] == (320 if name == "all" else 91), "history result")
        check(conf["prior_complete_periods"] == expected[name], "prior copies")
        check(conf["earlier_removed"] + conf["period_removed"] == 7521, "cut size")
        check(conf["prefix"] == 97831 + 2080 - 7521, "equal length")
        check(0 <= r["lead_match"] <= r["generated"] <= 384, "follow-up length")
        check(span(r["segments"], r["generated"]) == r["matched64"], "history overlap")
        check(span(r["echoes"], r["generated"]) == r["from_prefix"], "history copies")
        original = next(t for t in samples["full"] if t["case"] == f"30-entry-{seed}")
        check((original["digest"] == r["sha256"]) == (r["lead_match"] == original["lead_match"] == 384), "reference replay")
    check(len(history["results"]) == 6 and seen == {(n, i) for n in expected for i in [1, 2]}, "history trials")
    check(len(compact) == len(fragments) == 1, "same short-history response and earlier fragment")
    print("PASS", len(completions), "completion replays and six equal-length history probes")


def main():
    runpy.run_path(str(HERE / "overlap.py"))["self_test"]()
    plan, samples = load("design.json"), load("samples.json")
    check_design(load("meta.json"), plan)
    check_rows(plan, samples)
    scores = check_positions()
    check_choice(scores)
    results = summarise(samples, scores)
    check_extra(samples)
    check(results == load("summary.json"), "summary differs")
    for arm, r in results.items():
        print(f"{arm:11} copied {r['copied']:4d}/{r['tokens']}, closed {r['closed']}/8, "
              f"calls {r['completed']}/8, controls {r['control_calls_valid']}/5")
    print("PASS 65 free continuations, 20 scored paths and 6,400 fixed positions")


if __name__ == "__main__":
    main()
