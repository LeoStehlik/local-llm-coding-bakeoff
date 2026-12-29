"""Regrade saved sqlite-utils implementations offline, without any inference."""

import hashlib
import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

base = Path(__file__).resolve().parents[3]
repo = Path(os.environ["SQLITE_UTILS_REPO"]).resolve()
rev = "8c3da23ae856055a67bb5325364e52fde8074ec4"
image = "qwen-coding-replay:20261204"
digest = "sha256:8e2b076126a6c1f174a8934f76d93bfe6e7755ea54ec654512053ef9fb073308"
assert (
    sp.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True).strip()
    == digest
)


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


tasks = base / "tasks/upsert"
assert (
    sha(tasks / "check_upserts.py")
    == "de6b6a4af4408a09957e08e46b3f2e16313404a44f8b5c02245f97fb9870c8c8"
)
out = Path("regraded.json")
if out.exists():
    raise FileExistsError(out)
data = {
    "image_id": digest,
    "base": rev,
    "fixtures": {n: sha(tasks / n) for n in ("check_upserts.py", "order_probe.py")},
    "patches": {},
}
for arm in ("talus-native-original", "talus-native-repeat", "strata-native-repeat", "talus-mtp"):
    p = base / "patches/titus-t2" / ("upsert-" + arm + ".patch")
    with tempfile.TemporaryDirectory() as d:
        with tempfile.TemporaryFile() as tmp:
            sp.run(["git", "-C", repo, "archive", rev], stdout=tmp, check=True)
            tmp.seek(0)
            sp.run(["tar", "-x", "-C", d], stdin=tmp, check=True)
        sp.run(
            ["git", "apply", "--include=sqlite_utils/**", "--whitespace=nowarn", p],
            cwd=d,
            check=True,
        )
        script = """python -m pip install -q --no-index --no-build-isolation --no-deps --target /tmp/pkg . >&2
python /fixtures/order_probe.py
echo ===
rc=0
python /fixtures/check_upserts.py || rc=$?
echo ===
echo "$rc"
"""
        r = sp.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--pids-limit",
                "80",
                "--cpus",
                "2",
                "--memory",
                "3g",
                "-e",
                "HOME=/tmp",
                "-e",
                "PYTHONPATH=/work:/tmp/pkg",
                "-v",
                f"{d}:/work",
                "-w",
                "/work",
                "-v",
                f"{tasks}:/fixtures:ro",
                image,
                "sh",
                "-ec",
                script,
            ],
            text=True,
            timeout=85,
            stdout=sp.PIPE,
            stderr=sp.PIPE,
        )
        Path(arm + ".log").write_text(r.stderr)
        r.check_returncode()
        order, large, exitcode = r.stdout.strip().split("\n===\n")
        obs = json.loads(order)
        extra = json.loads(large)
        print(
            arm,
            r.stderr.splitlines()[-1],
            {k: v["sequential"] == v["bulk"] for k, v in obs.items()},
            flush=True,
        )
        data["patches"][arm] = {
            "sha256": sha(p),
            "order": obs,
            "writes": extra,
            "exit": int(exitcode),
        }
out.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
if data != json.loads(Path(__file__).with_name("archive.json").read_bytes()):
    raise ValueError("Grading result changed")
print("The archived write checks matched.")
