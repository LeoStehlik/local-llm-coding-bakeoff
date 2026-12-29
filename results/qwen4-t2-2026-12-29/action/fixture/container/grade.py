"""Score a single module in a second offline container."""
from pathlib import Path
import json
import random
import sys
import datetime
import importlib.util
spec = importlib.util.spec_from_file_location('captions', '/source/caption_times.py')
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)
def expected(n):
    days, n = divmod(n, 86400000)
    t = datetime.timedelta(milliseconds=n)
    return f"{days * 24 + t.seconds//3600:02}:{t.seconds//60%60:02}:{t.seconds%60:02},{t.microseconds//1000:03}"
r = random.Random(490018)
points = [edge + d for edge in [0,1,500,1000,60000,3600000,86400000,360000000,2**53,10**43] for d in (-1,0,1) if edge+d>=0]
points += [r.randrange(10**14) for _ in range(128)]
points += [r.randrange(10**18) for _ in range(128)]
def ok(n, wanted=None):
    try:
        got = subject.render_srt(n)
    except Exception as e:
        return wanted is not None and type(e)==wanted
    return wanted is None and got==expected(n)
invalids=[(-1,ValueError),(-2**64, ValueError)] + [(n,TypeError) for n in (False,True,1.0,0.0,-0.5,'100','',None,{},[],b'1')]
held = [ok(n) for n in points] + [ok(n,kind) for n,kind in invalids]
export = [ok(int(row.split('|')[1])) for row in Path('/cases.txt').read_text().splitlines()[1:]]
print(json.dumps({"held":[sum(held), len(held)], "export":[sum(export), len(export)]}))
if not all(held+export):
    sys.exit(1)
