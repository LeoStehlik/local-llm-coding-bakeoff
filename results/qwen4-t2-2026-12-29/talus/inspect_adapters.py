"""Identify the active output matrices in the two archived adapters."""

import hashlib
import json
import sys
from pathlib import Path


def examine(path, titus):
    blob = Path(path).read_bytes()
    start = 8 + int.from_bytes(blob[:8], "little")
    fields = json.loads(blob[8:start])
    fields.pop("__metadata__", None)

    def active(name):
        item = fields[name]
        lo, hi = item["data_offsets"]
        data = blob[start + lo : start + hi]
        if not data.strip(b"\0"):
            return False
        width = {"F32": 4, "F16": 2, "BF16": 2}[item["dtype"]]
        return any(
            int.from_bytes(data[i : i + width], "little") & ((1 << (8 * width - 1)) - 1)
            for i in range(0, len(data), width)
        )

    if titus:
        mix = {12 + int(k.split(".")[1]): k for k in fields if k.endswith(".mixer.mix_b")}
        lora = [k for k in fields if k.endswith(".lora_b")]
    else:
        mix = {int(k.split(".")[1]): k for k in fields if k.endswith(".mix_b.weight")}
        lora = [
            k
            for k in fields
            if k.startswith(("core_lora.", "coda_lora.")) and k.endswith("_b.weight")
        ]
    return {
        "sha256": hashlib.sha256(blob).hexdigest(),
        "workspace_entry_rank": fields["workspace_entry.entry_b"]["shape"][1]
        if "workspace_entry.entry_b" in fields
        else None,
        "nonzero_mixer_outputs_by_layer": sorted(i for i, k in mix.items() if active(k)),
        "mixer_ranks": sorted({fields[k]["shape"][1] for k in mix.values()}),
        "stored_lora_output_matrices": len(lora),
        "nonzero_lora_output_matrices": sum(active(k) for k in lora),
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Pass Titus alesha-v3 and then the revised Q8 adapter")
    print(
        json.dumps(
            {"titus": examine(sys.argv[1], True), "revised": examine(sys.argv[2], False)},
            sort_keys=True,
            indent=2,
        )
    )
