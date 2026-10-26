# Отбор кандидатов из web_index.json (+ страниц, снятых браузером) для полного чтения.
# RSS: берём записи с временем в [from, to] (from — с запасом для «ситуации целиком»).
# Страницы без RSS: ссылки из ленты; у официальных сайтов — первые N, у СМИ — только совпавшие с ключевыми словами.
# Запуск: python3 pick_candidates.py raw_dir FROM_ISO TO_ISO [seen.txt] > candidates.jsonl
# seen.txt (необязательно): URL публикаций, уже виденных в прошлых обзорах, по одному в строке; они пропускаются.
# Страницы без даты (via=page): время не ищем, note='дата/время отсутствуют'; 'fetch' = True только при совпадении с ключевыми словами
# (остальные — только заголовок, страницу целиком не скачиваем).
import sys, os, re, json, html, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
raw, t0, t1 = sys.argv[1], sys.argv[2], sys.argv[3]


def to_utc(s):
    # Время из ленты — ISO в UTC («2026-10-26T13:36:46+00:00»), сравнение идёт строками.
    # Аргумент вида «2026-10-26 16:06» (без T и пояса) считаем московским временем и переводим в UTC.
    # Раньше такой аргумент сравнивался с ISO как строка, и все материалы с RSS молча отбрасывались (26.10).
    import datetime
    if re.search(r'(Z|[+-]\d\d:\d\d)$', s) and 'T' in s: return s
    d = datetime.datetime.fromisoformat(s.replace('Z', '')).replace(tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
    return d.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')


t0, t1 = to_utc(t0), to_utc(t1)
SEEN = set(l.strip() for l in open(sys.argv[4])) if len(sys.argv) > 4 else set()

KW = re.compile(r'ukrain|україн|украин|ucrain|ukrajin|ουκραν|украјин|украин|ukrayna|ukrán|oekra|ucraïn|ukraïn|úkraín|ukrai|kyiv|kiev|київ|киев|kijev|kijów|kyjev|'
                r'zelensk|зеленськ|зеленск|selensk|zełensk|zelenski|putin|путин|путін|πούτιν|russ|росі|росси|русиј|rosj|rosji|rusi|rusk|rusya|venäj|venemaa|krievij|ρωσ|orosz|'
                r'rusland|ryssl|kreml|кремл|nato|нато|otan|sanction|sankc|sanzion|санкц|ceasefire|waffenstill|cessez|tregua|перемир|peace|frieden|paix|pace |мир |'
                r'drone|дрон|sybiha|сибіг|korecki|корецьк|budanov|буданов', re.I)

def load(f):
    try: return json.load(open(f))
    except Exception: return None

S = {s['n']: s for s in json.load(open(f'{raw}/sources.json'))}
idx = load(f'{raw}/web/web_index.json')
from web_sources_lib import links  # noqa
out = []
for r in idx:
    s = S[r['n']]
    official = s['type'] != 'СМИ' and s['type'] != 'Информагентство'
    items = r.get('items') or []
    timed = [i for i in items if i.get('time')]
    if timed:
        for i in timed:
            if t0 <= i['time'] <= t1:
                out.append({'n': r['n'], 'url': i['url'], 'title': i['title'], 'time': i['time'], 'desc': i.get('desc', ''), 'via': 'rss',
                            'kw': bool(KW.search(i['title'] + ' ' + i.get('desc', '')))})
        continue
    L = r.get('links') or []
    br = f'{raw}/web/br/{r["n"]}.html'
    if os.path.exists(br):
        x = open(br).read()
        L2 = links(r['url'], x)
        if len(L2) > len(L): L = L2
    if official:
        pick = L[:25]
    else:
        pick = [l for l in L if KW.search(l['title'] + ' ' + urllib.parse.unquote(l['url']))][:60]
    for l in pick:
        if l['url'] in SEEN: continue
        kw = bool(KW.search(l['title'] + ' ' + urllib.parse.unquote(l['url'])))
        out.append({'n': r['n'], 'url': l['url'], 'title': l['title'], 'time': None, 'note': 'дата/время отсутствуют', 'via': 'page', 'kw': kw, 'fetch': kw})
n_rss = sum(1 for o in out if o['via'] == 'rss')
n_feeds = sum(1 for r in idx if any(i.get('time') for i in (r.get('items') or [])))
print(f'# окно UTC {t0} — {t1}; источников с лентой, где есть время: {n_feeds}; материалов из лент в окне: {n_rss}', file=sys.stderr)
for o in out:
    print(json.dumps(o, ensure_ascii=False))
