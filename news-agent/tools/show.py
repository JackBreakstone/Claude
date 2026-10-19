# Печать статьи: заголовок, время, все абзацы (или только с лицами ±1). Запуск: python3 show.py [-a] file_or_id ...
import sys, os, json, glob
sys.path.insert(0, os.path.dirname(__file__))
from persons_kw import who
allp = '-a' in sys.argv
for a in [x for x in sys.argv[1:] if x != '-a']:
    f = a if a.endswith('.json') else (glob.glob(f'art*/{a}.json') + glob.glob(f'*/art/{a}.json'))[0]
    d = json.load(open(f))
    print('=' * 8, d['title'], '|', d['published'], '|', d['modified'], '|', d['url'])
    P = d['paras']
    keep = set(range(len(P))) if allp else {j for i, p in enumerate(P) if who(p) for j in (i - 1, i, i + 1) if 0 <= j < len(P)}
    for i in sorted(keep): print(f'[{i}]', P[i])
