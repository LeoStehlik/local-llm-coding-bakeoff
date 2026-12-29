"""Count generated positions in matching windows. Inputs stay on the local machine."""

import json
import sys


def windows(seq, width):
    for i in range(len(seq) - width + 1):
        yield tuple(seq[i : i + width])


def intervals(indices, width):
    """Union of half-open intervals. Overlapping matches count once."""
    spans = []
    for i in indices:
        if spans and i <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], i + width)
        else:
            spans.append([i, i + width])
    return spans


def score(prefix, cycle, generated, width=64):
    """Separate reference overlap from repetition of content already in the supplied prefix."""
    if width <= 0 or len(cycle) < width:
        raise ValueError("the reference period must cover the window")
    rotations = set(windows(cycle + cycle[: width - 1], width))
    seen = rotations.intersection(windows(prefix, width))
    stream = list(windows(generated, width))
    matches = intervals((i for i, t in enumerate(stream) if t in rotations), width)
    copied = intervals((i for i, t in enumerate(stream) if t in seen), width)
    return {
        "segments": matches,
        "matched64": sum(b - a for a, b in matches),
        "echoes": copied,
        "from_prefix": sum(b - a for a, b in copied),
    }


def self_test():
    c = list(range(100))
    rotated = c[75:] + c[:75]
    for prefix, reply, shared, copied in [
        ([], rotated, 100, 0),
        (c, rotated, 100, 75),
        (rotated, rotated, 100, 100),
        (c, c[:63], 0, 0),
        (c, c[:64], 64, 64),
        (c, c + [999] + c, 200, 200),
        (c + c, rotated * 3, 300, 300),
        (c + c, list(range(1000, 1150)), 0, 0),
    ]:
        got = score(prefix, c, reply)
        if (got["matched64"], got["from_prefix"]) != (shared, copied):
            raise ValueError(got)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        print("PASS overlap")
    elif not sys.argv[1:]:
        data = json.load(sys.stdin)
        print(json.dumps(score(data["prefix"], data["cycle"], data["generated"])))
    else:
        raise SystemExit("use --self-test or send an object with prefix, cycle and generated arrays")
