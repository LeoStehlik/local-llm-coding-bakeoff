"""Check the caption result and regenerate its public inputs with stock Python."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(receipt):
    src = ROOT / "fixture"
    check(sha(src / "src/caption_times.py") == receipt["baseline"], "original file")
    check(
        receipt["stats"]["prompt_sha256_sent"]
        == hashlib.sha256((src / "prompt.txt").read_text().strip().encode()).hexdigest(),
        "prompt",
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fixture"
        shutil.copytree(src, path)
        (path / "src/docs").mkdir(exist_ok=True)
        (path / "src/test_caption_times.py.txt").rename(path / "src/test_caption_times.py")
        subprocess.run([sys.executable, "-ISB", str(path / "cases.py")], check=True)
        for name, expected in receipt["original"].items():
            check(sha(path / "src" / name) == expected, name)
    check(
        receipt["initial_grade"] == {"held": [19, 298], "export": [64, 470]}
        and receipt["reference_grade"] == {"held": [298, 298], "export": [470, 470]},
        "controls",
    )


def main():
    job = json.loads((ROOT / "receipt.json").read_text())
    fixture(job)
    who = job["identity"]
    check(
        who["mode"] == "two" and not who["mtp"] and who["params"]["loop-passes"] == "2", "identity"
    )
    check(
        who["binary"] == json.loads((ROOT.parent / "identities.json").read_text())["binary"],
        "worker",
    )
    check(
        job["tool_settings"]
        == {
            "temperature": 0.2,
            "top_p": 0.95,
            "top_k": 20,
            "max_tokens": 32768,
            "min_p": 0,
            "presence_penalty": 0,
            "repeat_penalty": 1,
            "reasoning_effort": "low",
        },
        "settings",
    )
    title, *calls = job["turns"]
    check(title["finish"] == "stop" and title["count"] == 2 and title["n"] == 1, "title")
    check([r["n"] for r in calls] == list(range(2, len(calls) + 2)), "call sequence")
    output = 0
    read = 0
    decode = 0
    peak = 0
    for row in calls:
        b = row["native"]
        parts = b["segments"]
        check(
            sum(m["output"] for m in parts) + 18 * (len(parts) - 1) + b["difference"]
            == b["server_count"],
            "worker counts",
        )
        if row.get("prompt") is not None:
            check(
                (parts[0]["prompt"], parts[0]["cached"]) == (row["prompt"], row["reused"]), "prompt"
            )
        for s in parts:
            check(
                s["cached"] + s["fresh"] + s.get("unread", 0) == s["prompt"] and s["offered"] == 0,
                "read",
            )
            output += s["output"]
            read += s["read_ms"]
            decode += s["decode_ms"]
            peak = max(peak, s["prompt"])
    check(0 < job["elapsed"] < 600, "time cap")
    check(
        who["adapter"] == "f950b67f8393ce57b9ab2fe603c066ea620c0ddaffecea777f5dd859f7dd4a72",
        "continuation",
    )
    check(
        len(calls) == 8
        and title["completion"] == 20
        and calls[-1]["finish"] == "stop"
        and all(c["finish"] == "tool_calls" for c in calls[:-1]),
        "completed calls",
    )
    check(
        all(
            c["completion"] == c["native"]["server_count"]
            and not c["native"]["difference"]
            and len(c["native"]["segments"]) == 1
            for c in calls
        ),
        "worker and HTTP outputs",
    )
    check(
        sum(c["completion"] for c in calls)
        == output
        == job["stats"]["recorded_generated_tokens"]
        == 1575,
        "task tokens",
    )
    check(
        sum(c["reasoning"] for c in calls) == 357 and calls[1]["prompt"] == 27814,
        "reasoning and long read",
    )
    check((peak, read, decode) == (29681, 58439, 49264), "native times and prompt size")
    check(
        job["observed"]["read_case_rows"] == 470
        and job["observed"]["visible_tests_passed_in_session"] == 6
        and Counter(job["observed"]["tool_sequence"]) == job["tools"]
        and job["observed"]["tool_sequence"][0] == "read",
        "in-session actions",
    )
    cross = job["crosscheck"]
    for name in ("starter", "submitted"):
        row = cross[name]
        check(row["ok"] + row["fail"] == row["ran"] == 6, name + " test method totals")
    check(
        cross["new_caught_regression"] == cross["new_named_tests"] == 3
        and cross["starter"]["ok"] == 1
        and cross["starter"]["exit"] == 1
        and cross["submitted"]["ok"] == 6
        and cross["submitted"]["exit"] == 0,
        "test sensitivity",
    )
    print(
        "New tests failing on the original and passing on the patch", cross["new_caught_regression"]
    )
    first = job["first_source_change"]
    changed = job["baseline"] != job["after"]
    check(first is None or 0 <= first <= job["elapsed"] + 3, "first edit")
    print(
        "Client seconds",
        round(job["elapsed"], 2),
        "first edit",
        None if first is None else round(first, 2),
        "completed",
        job["stats"]["idle_outcome"] == "succeeded",
    )
    print(
        "Excluding title",
        len(calls),
        "calls",
        output,
        "generated",
        peak,
        "largest native prompt",
        read,
        "ms read",
        decode,
        "ms decode",
        round(1000 * output / decode, 2),
        "tok/s",
    )
    reps = [v["tandem"] for v in job["reasoning_parts"] if v["tandem"]]
    print(
        "Saved reasoning parts",
        len(job["reasoning_parts"]),
        "parts with detected repeats",
        len(reps),
        "copied positions",
        sum(s["matched"] for s in reps),
    )
    print(
        "Recorded grades",
        job["grade"],
        "source changed",
        changed,
        "test files added or changed",
        job["test_edits"],
    )
    passed = (
        changed
        and job["clean"]
        and job["vtt_same"]
        and job["export_file_same"]
        and job["test_edits"] > 0
        and job["tests_passed"]
        and job["grade"] == job["reference_grade"]
        and job["stats"]["idle_outcome"] == "succeeded"
    )
    print("One-ticket acceptance", passed)
    check(
        passed and first is not None and 54 <= first < 55 and 115 <= job["elapsed"] < 116,
        "recorded result",
    )
    check(
        len(job["reasoning_parts"]) == len(calls)
        and not reps
        and max(x["tokens"] for x in job["reasoning_parts"]) == 102,
        "saved segments",
    )
    if passed:
        check(job["stats"]["exit"] == 0 and not job["stats"]["timed_out"], "successful job")


if __name__ == "__main__":
    main()
