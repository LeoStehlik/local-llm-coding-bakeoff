"""Recompute the four experimental file digests from the exact revised adapter, in memory."""

import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
KEEP = {15, 19, 23, 27}


def masked(raw, spec):
    """Retain the original header, offsets, factors, gates, norms and worker layout."""
    start = 8 + struct.unpack_from("<Q", raw)[0]
    header = json.loads(raw[8:start])
    out = bytearray(raw)
    seen, groups, lora, changes = set(), set(), 0, 0
    for name, row in header.items():
        if not name.endswith("_b.weight"):
            continue
        i, j = row["data_offsets"]
        if row["dtype"] != "F32" or not 0 <= i < j <= len(raw) - start:
            raise ValueError("unexpected tensor")
        if not any(raw[start + i : start + j]):
            raise ValueError("the baseline output was already zero")
        group, layer, *_ = name.split(".")
        groups.add(group)
        if group == "mixers":
            seen.add(int(layer))
            drop = int(layer) not in spec["mixers"]
        elif group in ("core_lora", "coda_lora"):
            lora += 1
            drop = spec["lora"] == 0
        else:
            raise ValueError("unexpected tensor group")
        if drop:
            out[start + i : start + j] = bytes(j - i)
            changes += 1
    if groups != {"mixers", "core_lora", "coda_lora"} or lora != 56 or seen != set(range(12, 28)):
        raise ValueError("wrong architecture")
    if set(spec["mixers"]) not in (seen, KEEP) or changes != spec["b_zeroed"]:
        raise ValueError("wrong intervention")
    return out


def main(source):
    meta = json.loads((HERE / "meta.json").read_text())
    raw = Path(source).read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["arms"]["full"]["sha256"]:
        raise ValueError("expected the original 900 + 72 update sidecar")
    for arm, spec in meta["arms"].items():
        digest = hashlib.sha256(masked(raw, spec)).hexdigest()
        if digest != spec["sha256"]:
            raise ValueError(arm)
        print(arm, digest)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 masks.py adapter.safetensors")
    main(sys.argv[1])
