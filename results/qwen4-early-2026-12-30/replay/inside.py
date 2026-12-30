"""Runs only inside the fixed, offline test container."""

import json
import os
import subprocess as sp
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.update(
    PYTHONPATH="/work:/tmp/pkg", PATH="/tmp/pkg/bin:" + os.environ["PATH"]
)
sp.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        "--no-index",
        "--no-deps",
        "--no-build-isolation",
        "--target",
        "/tmp/pkg",
        ".",
    ],
    check=True,
    stdout=sys.stderr,
)


def run(kind, targets):
    path = "/tmp/" + kind + ".xml"
    r = sp.run(
        [sys.executable, "-m", "pytest", "-q", "--junitxml=" + path, *targets],
        check=False,  # Expected failures are part of the grade.
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        text=True,
        timeout=240,
    )
    if not Path(path).exists():
        raise RuntimeError("No pytest summary: " + r.stdout[-700:])
    cases = ET.parse(path).findall(".//testcase")
    fail = [v.get("name") for v in cases if v.find("failure") is not None]
    error = [v.get("name") for v in cases if v.find("error") is not None]
    skipped = sum(v.find("skipped") is not None for v in cases)
    if error or fail:
        print(r.stdout[-2000:], file=sys.stderr)
    return {
        "passed": len(cases) - len(fail) - len(error) - skipped,
        "total": len(cases),
        "skipped": skipped,
        "failed": fail,
        "errors": error,
        "rc": r.returncode,
    }


if sys.argv[1] == "limits":
    # Separate diagnostic. Only the connection limit and its readback vary.
    original = Path("/opt/test_get_many_hidden.py").read_text()
    result = {}
    for n in (9, 33, 34):
        probe = original.replace(
            "conn.setlimit(limit,9)", f"conn.setlimit(limit,{n})"
        ).replace("conn.getlimit(limit)==9", f"conn.getlimit(limit)=={n}")
        if (probe == original) != (n == 9):
            raise ValueError("Unexpected fixture")
        path = Path(f"/tmp/quota_{n}.py")
        path.write_text(probe)
        result[str(n)] = run(f"limit_{n}", [f"{path}::test_limit_and_composite_split"])
elif sys.argv[1] == "author":
    result = {"author": run("author", sys.argv[2:])}
else:
    result = {"acceptance": run("acceptance", ["/opt/test_get_many_hidden.py"])}
    if sys.argv[1] == "full":
        result["upstream"] = run("upstream", ["tests"])
print(json.dumps(result, sort_keys=True))
