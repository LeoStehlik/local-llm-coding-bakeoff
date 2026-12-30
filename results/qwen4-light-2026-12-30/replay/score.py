"""Replay one submitted patch on the pinned sqlite-utils tree in an offline container.

Run as an ordinary user from this checkout. Only the implementation is applied
unless --author is requested. The agent's tests never participate in its grade.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "8c3da23ae856055a67bb5325364e52fde8074ec4"
CONTROLS = ("base", "positive", "per-row")
ARMS = ("one", "two", "continued")
sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
from replay import snapshot


def apply(tree, arm, author, receipt):
    if arm == "base":
        return
    if arm in CONTROLS:
        impl = tree / "sqlite_utils/db.py"
        original = impl.read_text()
        reference = (ROOT / "replay/reference.txt").read_text() + "\n"
        if arm == "per-row":
            reference = reference.replace("min(batch_size,", "min(1,")
        marker = "    def get("
        if original.count(marker) != 1:
            raise ValueError("Unexpected base")
        impl.write_text(original.replace(marker, reference + marker))
        return
    patch = ROOT / "patches" / (arm + ".patch")
    if hashlib.sha256(patch.read_bytes()).hexdigest() != receipt["run"]["patch_sha256"]:
        raise ValueError("Patch has changed")
    include = ["--include=sqlite_utils/**"]
    if author:
        include.append("--include=tests/**")
    subprocess.run(
        ["git", "apply", "--allow-empty", "--whitespace=nowarn", *include, str(patch)],
        cwd=tree,
        check=True,
    )


def run(repo, image, arm, mode, receipt):
    test = ROOT / "task/test_get_many_hidden.py"
    hidden = hashlib.sha256(test.read_bytes()).hexdigest()
    if hidden != "b900d042a96ba72911aaf2cc4ada0a126aacad38f8ad02767a0e44b5a9d60892":
        raise ValueError("Acceptance tests changed")
    if mode == "names":
        test = ROOT / "task/test_names_after.py"
    author = mode == "author"
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp) / "src"
        snapshot(repo.resolve(), BASE, tree)
        apply(tree, arm, author, receipt)
        args = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--pids-limit",
            "192",
            "--memory",
            "3g",
            "--cpus",
            "3",
            "--init",
            "-e",
            "HOME=/tmp",
            "-e",
            "PIP_NO_INDEX=1",
            "-v",
            f"{tree}:/work",
            "-w",
            "/work",
            "-v",
            f"{ROOT / 'replay/inside.py'}:/opt/inside.py:ro",
        ]
        if not author:
            args.extend(["-v", f"{test}:/opt/test_get_many_hidden.py:ro"])
        targets = receipt["author_files"] if author else []
        args.extend([image, "python", "/opt/inside.py", mode, *targets])
        return json.loads(subprocess.check_output(args, timeout=360, text=True))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--upstream",
        required=True,
        type=Path,
        help="Local Git repository containing the pinned revision",
    )
    cli.add_argument("--image", default="qwen-coding-replay:20261204")
    cli.add_argument("arm", choices=[*CONTROLS, *ARMS])
    mode_group = cli.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--full", action="store_true", help="Include the original upstream suite"
    )
    mode_group.add_argument(
        "--author",
        action="store_true",
        help="Run the submitter's test files separately",
    )
    mode_group.add_argument(
        "--names", action="store_true", help="Run the separate table name checks"
    )
    a = cli.parse_args()
    if a.names:
        if a.arm not in ("positive", "two", "continued"):
            cli.error("Use --names on positive or on a two-pass submission")
        receipt = {} if a.arm == "positive" else json.loads(
            (ROOT / "measurements" / (a.arm + ".json")).read_text()
        )
        result = run(a.upstream, a.image, a.arm, "names", receipt)["acceptance"]
        print(a.arm, json.dumps(result, sort_keys=True))
        reference = ROOT / "measurements" / "names-after.json"
        if reference.exists() and result != json.loads(reference.read_text())[a.arm]:
            raise ValueError("Table name replay changed")
        return
    folder = ROOT / "measurements"
    if a.arm in CONTROLS:
        if a.author or (a.full and a.arm != "base"):
            cli.error(
                "Use --full on base or submitted patches and --author on submitted patches"
            )
        record = {}
        expected = json.loads((folder / "grader-controls.json").read_text())[a.arm]
    else:
        record = json.loads((folder / (a.arm + ".json")).read_text())
        if a.author and not record["author_files"]:
            print(a.arm, "submitted no pytest file")
            return
        expected = {"author": record["author_grade"]} if a.author else record["grade"]
    mode = "author" if a.author else "full" if a.full else "check"
    got = run(a.upstream, a.image, a.arm, mode, record)
    wanted = (
        {"author"}
        if a.author
        else {"acceptance", "upstream"}
        if a.full
        else {"acceptance"}
    )
    if set(got) != wanted:
        raise SystemExit("Missing or unexpected summary")
    for group, counts in got.items():
        print(
            a.arm,
            group,
            counts["passed"],
            "of",
            counts["total"],
            "skipped",
            counts["skipped"],
        )
        if counts != expected[group]:
            raise SystemExit(f"Grade differs from the original {group} receipt")


if __name__ == "__main__":
    main()
