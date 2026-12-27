"""Replay both one-pass and two-pass production diffs in disposable CPU containers."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile


def six_rows():
    from sqlite_utils import Database

    results = {}
    for batch in (3, 6):
        for limit in (6, 7, 8, 33):
            db = Database(memory=True)
            with db.conn:
                db.execute("CREATE TABLE t(id INTEGER PRIMARY KEY, a, b, c)")
                db.conn.executemany("INSERT INTO t VALUES (?,?,?,?)", [(i, i, -i, 7) for i in range(6)])
                db.execute("CREATE TABLE log(id)")
                for event in ("INSERT", "UPDATE"):
                    db.execute(f"CREATE TRIGGER log_{event} AFTER {event} ON t "
                               "BEGIN INSERT INTO log VALUES(NEW.id); END")
            db.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, limit)
            records = ({"id": i, "b" if 0 < i < 5 else "a": i + 10} for i in range(6))
            db["t"].upsert_all(records, pk="id", batch_size=batch)
            results[f"tiny-{batch}-{limit}"] = [r[0] for r in db.execute("SELECT id FROM log ORDER BY rowid")]
            db.conn.close()
    return results


def rebuild():
    from sqlite_utils import Database

    db = Database(memory=True)
    db.execute("CREATE TABLE t(v int check(v>0 -- last line\n))")
    result = {"before": db["t"].schema}
    try:
        db["t"].transform()
        result["rebuilt"] = True
    except sqlite3.OperationalError as error:
        result.update(rebuilt=False, error=f"OperationalError {error}")
    result["after"] = db["t"].schema
    try:
        db.execute("INSERT INTO t VALUES(-1)")
        result["enforced"] = False
    except sqlite3.IntegrityError:
        result["enforced"] = True
    db.conn.close()

    from replay_flash_next_probes import repeat_drop

    result["drops"] = {}
    for column in ("b", "title"):
        db = Database(memory=True)
        result["drops"][column] = repeat_drop(db, column)
        result["columns"] = result["drops"][column]["first"]
        db.conn.close()
    return result


def main():
    from replay import ROOT, CARD, grade, snapshot
    from replay_glimmer_r6 import check_trace, check_shape
    from verify_flash_next_r2 import check, read, sha

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True, help="Local sqlite-utils Git repository")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    parser.add_argument("--full", action="store_true", help="Include the original full test suite")
    parser.add_argument("--ordered", action="store_true",
                        help="replay only the v2026.12.2 two-pass submissions")
    parser.add_argument("--task", choices=("upsert", "checks"), help="restrict replay to this ticket")
    args = parser.parse_args()
    saved = ROOT / "results/glimmer-t2"
    scores = read(saved / "scorecard.json")
    writes = read(saved / "writes.json")
    schemas = read(saved / "rebuilds.json")
    builds = ("preview", "T2")
    if args.ordered:
        release = ROOT / "results/glimmer-2026.12.2"
        records = read(release / "runs.json")["results"]
        builds = ("2026.12.2",)
        scores[builds[0]] = {k: v[builds[0]] for k, v in records.items()}
        writes[builds[0]] = read(release / "writes.json")
        if args.task != "upsert":
            schemas[builds[0]] = read(release / "rebuilds.json")
    for build in builds:
        for task in ([args.task] if args.task else ("upsert", "checks")):
            if args.ordered:
                patch = ROOT / f"patches/glimmer-2026.12.2/{task}.patch"
                check("production diff", sha(patch.read_bytes()), scores[build][task]["patch_sha256"])
            else:
                patch = ROOT / f"patches/glimmer-t2/{build}-{task}.patch"
            base = CARD["tasks"][task]["base"]
            with tempfile.TemporaryDirectory() as work:
                source = Path(work) / "checkout"
                snapshot(args.upstream, base, source)
                subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch)], cwd=source, check=True)
                probe = ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--cpus", "1",
                         "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "PIP_NO_INDEX=1",
                         "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{source}:/work", "-w", "/work",
                         "-v", f"{ROOT / 'scripts'}:/bench:ro", args.image, "sh", "-ec",
                         "python -m pip install -q --no-index --no-build-isolation --no-deps --target /tmp/pkg . >&2"
                         " && python -B /bench/replay_glimmer_t2.py --inside " + task]
                observed = json.loads(subprocess.check_output(probe, timeout=180))
                if task == "upsert":
                    check("six-row trigger logs", observed, {k: v["observed_ids"] for k, v in writes[build]["six"].items()})
                    check_trace(source, args.image, writes[build], False)
                    check_shape(source, args.image, task, writes[build])
                else:
                    observed["drops"].update(commit=base, patch_sha256=sha(patch.read_bytes()))
                    check("first and second rebuilds", observed, schemas[build])
                full = ["--full"] if args.full else []
                observed = grade(source, args.image, task, "score", *full)
                for suite in ["acceptance", "regression"] + (["full"] if args.full else []):
                    result = observed[suite]
                    expected = scores[build][task]["score"][suite]
                    check("pytest result", result.pop("rc"), int(bool(expected["failed"] or expected["errors"])))
                    check(suite, result, expected)
                a = scores[build][task]["score"]["acceptance"]
                print(build, task, f"{a['passed']}/{a['total']}", "reproduced, including expected failures", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--inside":
        print(json.dumps({"upsert": six_rows, "checks": rebuild}[sys.argv[2]]()))
    else:
        main()
