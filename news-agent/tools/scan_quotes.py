# По скачанным статьям (art/*.json) ищет абзацы, где названо лицо из справочника, и абзацы с кавычками рядом с ним.
# Печатает компактную сводку для ручного разбора. Запуск: python3 scan_quotes.py index.jsonl [index2.jsonl ...]
import sys, os, json, re
sys.path.insert(0, os.path.dirname(__file__))
from persons_kw import who

Q = re.compile(r'[«»“”„"]|„|«')
for f in sys.argv[1:]:
    for line in open(f):
        r = json.loads(line)
        if 'file' not in r: continue
        d = json.load(open(r['file']))
        paras = d['paras']
        hits = []
        for i, p in enumerate(paras):
            w = who(p)
            if w:
                ctx = [paras[j] for j in range(i, min(i + 3, len(paras))) if Q.search(paras[j])]
                hits.append((i, w, Q.search(p) is not None))
        names = sorted({n for _, w, _ in hits for n in w} | set(who(d['title'])))
        if not names: continue
        quoted = sum(1 for _, _, q in hits if q)
        print(json.dumps({'url': d['url'], 'title': d['title'][:150], 'pub': d['published'], 'mod': d['modified'],
                          'names': names, 'paras': len(paras), 'quoted_hits': quoted, 'file': r['file']}, ensure_ascii=False))
