"""Audit the archived Talus comparison using public counters only."""

import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[2]


def read(path):
    return json.loads((root / path).read_bytes())


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256((repo / path).read_bytes()).hexdigest()


def totals(w):
    checks = list(w["probes"].values())
    revisions = w["revisions"]
    check(len(checks) == 104 and len(revisions) == 7, "matrix size")
    return (
        sum(c["payload"] for c in checks),
        sum(c["trace"] for c in checks),
        sum(c["payload_ok"] and not c["bad_revisions"] for c in revisions),
    )


def main():
    a = read("archive.json")
    old = read("../../titus-t2/strata-native-repeat.json")
    native = read("../../titus-t2/native-repeat/results.json")
    high = read("../high/receipt.json")
    low = read("../retry/receipt.json")
    layout = read("layout.json")
    check(a["base"] == high["run"]["base"] == low["run"]["base"] == old["task_revision"], "base")
    check(a["image_id"] == "sha256:" + high["evidence"]["docker_image"], "image")
    for name, digest in a["fixtures"].items():
        check(sha("tasks/upsert/" + name) == digest, name)
    check(
        old["conditions"]["reasoning_effort"] == native["config"]["reasoning_effort"] == "high",
        "historical effort",
    )
    check(
        old["talus_native_repeat"]["prompt_sha256"]
        == old["talus_native_original"]["prompt_sha256"]
        == high["run"]["prompt_sha256"],
        "ticket",
    )
    check(
        layout["titus"]["sha256"]
        == native["config"]["adapter_sha256"]
        == old["conditions"]["adapter_sha256"],
        "Titus",
    )
    check(
        layout["revised"]["sha256"] == high["identity"]["adapter"] == low["identity"]["adapter"],
        "revised",
    )
    check(layout["titus"]["nonzero_mixer_outputs_by_layer"] == [15, 19, 23, 27], "four mixers")
    check(
        layout["revised"]["nonzero_mixer_outputs_by_layer"] == list(range(12, 28)), "sixteen mixers"
    )
    check(
        [layout[k]["nonzero_lora_output_matrices"] for k in ("titus", "revised")] == [0, 56], "LoRA"
    )
    expected = {
        "talus-native-original": (104, 104, 7),
        "talus-native-repeat": (82, 28, 4),
        "strata-native-repeat": (104, 52, 4),
        "talus-mtp": (91, 28, 4),
    }
    for arm, score in expected.items():
        p = a["patches"][arm]
        check(sha("patches/titus-t2/upsert-" + arm + ".patch") == p["sha256"], arm)
        check(totals(p["writes"]) == score and p["exit"] == int(score != (104, 104, 7)), arm)
        print(arm, score)
    check(a["patches"]["talus-native-original"]["writes"] == low["writes"], "original matches low")
    repeat = a["patches"]["talus-native-repeat"]
    check(
        repeat["writes"] == high["writes"] and repeat["order"] == high["order_examples"],
        "repeat matches high",
    )
    talus = read("talus-edit.json")
    t = old["cost_to_first_edit"]["talus_repeat"]
    check(len(talus) == t["through_turn"] == 17, "Talus edit")
    output = sum(c["output"] for c in talus)
    decode = sum(c["decode_ms"] for c in talus) / 1000
    prefill = sum(c["prefill_ms"] for c in talus) / 1000
    rate = output / decode
    check(
        (round(prefill, 2), round(decode, 2), round(rate, 2))
        == (t["engine_prefill_seconds"], t["engine_decode_seconds"], t["native_weighted_tps"]),
        "Talus counters",
    )
    first = high["stats"]["first_edit_s"]["code"]
    cutoff = first + high["final_check"]["start_lag_s"]
    calls = [r for r in high["calls"][1:] if r["started_s"] <= cutoff]
    check(
        calls[-1]["n"] == 28
        and abs(calls[-1]["started_s"] + calls[-1]["wallMs"] / 1000 - cutoff) < 0.2,
        "first edit",
    )
    segs = [s for c in calls for s in c["native"]["segments"]]
    n = sum(s["output"] for s in segs)
    dec = sum(s["decode_ms"] for s in segs) / 1000
    pre = sum(s["read_ms"] for s in segs) / 1000
    check((output, n) == (24164, 57152), "through-edit worker tokens")
    check(sum(v["out"] for v in high["final_check"]["assistant"][:26]) == 55265, "client output")
    delta = first - t["first_edit_seconds"]
    pieces = ((n - output) / rate, dec - n / rate, pre - prefill)
    check(
        [round(x) for x in pieces] == [904, 247, 248] and abs(sum(pieces) - delta) < 1,
        "first-edit cost",
    )
    print(
        "Gap, volume, decode speed, prompt, residual in seconds",
        [round(x, 3) for x in (delta, *pieces, delta - sum(pieces))],
    )


if __name__ == "__main__":
    main()
