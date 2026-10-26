# Набор источников для прогона по номерам из таблицы источников (№ п/п = строка - 1).
# Запуск: python3 select_sources.py "1,3-9,14" outdir
# Пишет outdir/sources.json (все), web_sources.json (сайты, kind=web), x.txt и tg.txt (имена аккаунтов).
import sys, os, re, json, openpyxl

XLSX = os.path.join(os.path.dirname(__file__), '..', 'data', 'Источники_новостного_агента_final_a1.xlsx')
spec, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

nums = []
for part in re.split(r'[,\s;]+', spec.strip()):
    if not part: continue
    a, _, b = part.partition('-')
    nums += range(int(a), int(b or a) + 1)
nums = sorted(set(nums))

wb = openpyxl.load_workbook(XLSX)
ws = wb['Источники']
rows = {i - 1: r for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2)}


# Лист «Кандидаты на включение в ист.»: агент читает его наравне с «Источниками» (решение Джека 26.10).
# Номер = 1000 + (строка - 1): первая строка данных = 1001. Ссылка вида «Google News RSS: site:домен» (или с готовым URL ленты).
def cand_row(r):
    _, country, name, link, typ, lang, prio = r[:7]
    link = (link or '').strip()
    m = re.search(r'https://news\.google\.com/rss/search\?\S+?(?=\s*$|\s+\(|\s+или)', link)
    d = re.search(r'site:([\w.-]+)', link)
    if not d: return None
    site = d.group(1)
    rss = m.group(0) if m else f'https://news.google.com/rss/search?q=site:{site}+when:2d&hl=en-US&gl=US&ceid=US:en'
    return (None, country, name + ' (кандидат)', f'https://{site}/', typ, lang, prio, rss)


cs = wb['Кандидаты на включение в ист.']
for i, r in enumerate(cs.iter_rows(min_row=2, values_only=True), start=2):
    c = cand_row(r) if r and r[3] else None
    if c: rows[1000 + i - 1] = c
missing = [n for n in nums if n not in rows or not rows[n][3]]
if missing: sys.exit(f'нет таких номеров в таблице: {missing}')

S, web, x, tg = [], [], [], []
for n in nums:
    _, country, name, url, typ, lang, prio = rows[n][:7]
    rss = rows[n][7] if len(rows[n]) > 7 else None
    url = url.strip()
    s = {'n': n, 'country': country, 'name': name, 'url': url, 'type': typ, 'lang': lang, 'priority': prio}
    if rss: s['rss'] = rss.strip()
    if 'x.com/' in url or 'twitter.com/' in url:
        s['kind'] = 'x'; x.append(url.rstrip('/').split('/')[-1].lstrip('@'))
    elif 't.me/' in url:
        s['kind'] = 'tg'; tg.append(url.rstrip('/').split('/')[-1])
    else:
        s['kind'] = 'web'; web.append(s)
    S.append(s)

json.dump(S, open(f'{out}/sources.json', 'w'), ensure_ascii=False, indent=0)
json.dump(web, open(f'{out}/web_sources.json', 'w'), ensure_ascii=False, indent=0)
open(f'{out}/x.txt', 'w').write('\n'.join(x) + '\n')
open(f'{out}/tg.txt', 'w').write('\n'.join(tg) + '\n')
print(f'источников {len(S)}: сайтов {len(web)}, X {len(x)}, Telegram {len(tg)}')
