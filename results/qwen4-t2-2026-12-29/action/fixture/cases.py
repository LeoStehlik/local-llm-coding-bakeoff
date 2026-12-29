"""Generate deterministic caption fixture for the isolated coding test."""
from pathlib import Path
import datetime as dt
import random

def correct(n):
    v=dt.timedelta(milliseconds=n)
    return f"{v.days*24+v.seconds//3600:02}:{v.seconds//60%60:02}:{v.seconds%60:02},{v.microseconds//1000:03}"

def examples(count):
    rng=random.Random(271280929)
    for n in (0,1,7,10,89,999,1000,59999,60000,60001,3599999,3600000,3600001,86399999,86400000,360000123):
        yield n
    for _ in range(count-16):
        yield rng.randrange(0, 98*3600*1000)
if __name__=="__main__":
    path=Path(__file__).parent/"src"/"docs"/"export-cases.txt"
    rows=["cue|elapsed_ms|srt|vtt"]
    for i,n in enumerate(examples(470)):
        s=correct(n)
        rows.append(f"{i:04}|{n}|{s}|{s.replace(',', '.')}")
    path.write_text("\n".join(rows)+"\n")
