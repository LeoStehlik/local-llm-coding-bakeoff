"""Count the longest exact repeat in a JSON array of integer token IDs on stdin.

Use a separate array for each output segment. No model or tokenizer is required.
"""

import collections
import json
import sys


def window(x, n=64):
    # Every square of period d>=n implies d-n+1 consecutive matching
    # n-windows exactly d places apart. Consider all equal pairs per offset.
    seen = collections.defaultdict(list)
    active = {}
    record = None
    for i in range(len(x) - n + 1):
        key = tuple(x[i : i + n]) if isinstance(x, list) else x[i : i + n]
        places = seen[key]
        for j in places:
            d = i - j
            if d < n:
                continue
            end, begin = active.get(d, (-2, 0))
            if end != i - 1:
                begin = j
            active[d] = (i, begin)
            matched = j + n - begin
            if matched < d or (record and matched <= record["matched"]):
                continue
            record = {
                "offset": begin,
                "period": d,
                "whole": 1 + matched // d,
                "matched": matched,
                "span": matched + d,
            }
        places.append(i)
    if record:
        lo, d, c = record["offset"], record["period"], record["whole"]
        assert x[lo : lo + d] * c == x[lo : lo + d * c]
        assert x[lo : lo + record["matched"]] == x[lo + d : lo + d + record["matched"]]
    return {
        "count": len(x),
        "windows": len(x) - n + 1,
        "repeat_windows": len(x) - n + 1 - len(seen),
        "tandem": record,
    }


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        x = list(range(91))
        assert window(x + x[:90])["tandem"] is None
        r = window(x * 3 + x[:21])["tandem"]
        assert (r["period"], r["whole"], r["matched"]) == (91, 3, 203)
        print("Exact, partial and incomplete copies checked.")
    else:
        ids = json.load(sys.stdin)
        if type(ids) != list or not all(type(x) == int and x >= 0 for x in ids):
            raise SystemExit("Expected one array of integer token IDs")
        print(json.dumps(window(ids) if len(ids) >= 128 else None))
