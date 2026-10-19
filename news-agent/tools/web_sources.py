# Обход сайтов из таблицы источников: страница-лента -> RSS (если есть) или ссылки со страницы.
# Запуск: python3 web_sources.py sources.json outdir   (sources.json: [{n, url, kind}...])
# Пишет outdir/pages/<n>.html, outdir/feeds/<n>.xml и outdir/web_index.json:
# по каждому источнику статус и список кандидатов {url, title, time?}.
import sys, os, re, json, html, urllib.request, urllib.parse, concurrent.futures, email.utils, datetime

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36'
src, out = sys.argv[1], sys.argv[2]
for d in ('pages', 'feeds'):
    os.makedirs(os.path.join(out, d), exist_ok=True)

def get(u, timeout=40):
    r = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                                           'Accept-Language': 'en,de;q=0.8,uk;q=0.7,ru;q=0.6'})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.status, resp.geturl(), resp.read().decode('utf8', 'ignore')

def iso(s):
    if not s: return None
    s = s.strip()
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(datetime.timezone.utc).isoformat()
    except Exception:
        pass
    try:
        d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
        if d.tzinfo is None: d = d.replace(tzinfo=datetime.timezone.utc)
        return d.astimezone(datetime.timezone.utc).isoformat()
    except Exception:
        return None

def parse_feed(x):
    items = []
    for it in re.findall(r'(?s)<item[ >].*?</item>|<entry[ >].*?</entry>', x):
        t = re.search(r'(?s)<title[^>]*>(.*?)</title>', it)
        l = re.search(r'(?s)<link[^>]*>(.*?)</link>', it) or re.search(r'<link[^>]+href="([^"]+)"', it)
        d = re.search(r'(?s)<(pubDate|published|updated|dc:date)[^>]*>(.*?)</\1>', it)
        desc = re.search(r'(?s)<(description|summary|content[^>]*)>(.*?)</(description|summary|content)>', it)
        clean = lambda s: html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<!\[CDATA\[|\]\]>', '', s or ''))).strip()
        items.append({'url': clean(l.group(1)) if l else None, 'title': clean(t.group(1)) if t else '',
                      'time': iso(clean(d.group(2))) if d else None, 'desc': clean(desc.group(2))[:400] if desc else ''})
    return items

def links(base, x):
    # href в двойных, одинарных кавычках и без кавычек (так пишут EEAS, Минобороны Болгарии и др.)
    res, seen = [], set()
    host = urllib.parse.urlparse(base).netloc.replace('www.', '')
    for a, b, c, txt in re.findall(r'''(?s)<a\b[^>]*?\bhref\s*=\s*(?:"([^"#]*)"|'([^'#]*)'|([^\s>"'#]+))[^>]*>(.*?)</a>''', x):
        href = a or b or c
        if not href: continue
        u = urllib.parse.urljoin(base, html.unescape(href))
        p = urllib.parse.urlparse(u)
        if p.scheme not in ('http', 'https') or host not in p.netloc: continue
        t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', txt))).strip()
        if len(t) < 25 or u in seen or len(p.path.strip('/')) < 3: continue
        seen.add(u); res.append({'url': u, 'title': t[:200]})
    return res

def one(s):
    n, u = s['n'], s['url']
    r = {'n': n, 'url': u}
    if s.get('rss'):  # RSS из столбца H таблицы: читается вместо ленты, время у каждой записи
        try:
            st, _, fx = get(s['rss'])
            its = parse_feed(fx)
            if its:
                open(f'{out}/feeds/{n}.xml', 'w').write(fx)
                r.update(status=st, mode='rss-table', feed=s['rss'], items=its); return r
        except Exception:
            pass
    try:
        st, final, x = get(u)
        r['status'] = st
    except Exception as e:
        r['status'] = 'ERR ' + str(e)[:80]
        return r
    if re.search(r'<(rss|feed)[\s>]', x[:2000]):
        open(f'{out}/feeds/{n}.xml', 'w').write(x)
        r['mode'] = 'rss'; r['items'] = parse_feed(x); return r
    open(f'{out}/pages/{n}.html', 'w').write(x)
    r['size'] = len(x)
    feeds = [urllib.parse.urljoin(final, html.unescape(f)) for f in
             re.findall(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]+href="([^"]+)"', x) +
             re.findall(r'<link[^>]+href="([^"]+)"[^>]+type="application/(?:rss|atom)\+xml"', x)]
    for f in feeds[:3]:
        try:
            _, _, fx = get(f, 25)
            its = parse_feed(fx)
            if its and any(i['time'] for i in its):
                open(f'{out}/feeds/{n}.xml', 'w').write(fx)
                r['mode'] = 'rss-auto'; r['feed'] = f; r['items'] = its
                break
        except Exception:
            pass
    r['links'] = links(final, x)
    r.setdefault('mode', 'page')
    return r

def from_html(r, x):
    if re.search(r'<(rss|feed)[\s>]', x[:2000]) or '<item' in x:
        r['mode'] = 'rss-browser'; r['items'] = parse_feed(html.unescape(x))
    else:
        # сайт мог переехать на другой домен (Euractiv -> rapporteur.com): берём адрес страницы из canonical
        c = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', x) or re.search(r'<meta[^>]+property="og:url"[^>]+content="([^"]+)"', x)
        r['mode'] = 'browser'; r['links'] = links(c.group(1) if c else r['url'], x)

S = [s for s in json.load(open(src)) if s['kind'] == 'web']
with concurrent.futures.ThreadPoolExecutor(12) as ex:
    res = list(ex.map(one, S))

# Сайты, закрытые для простого запроса (403, обрыв), открываем настоящим браузером, как в пилотах.
fail = [r for r in res if str(r.get('status')).startswith('ERR') or not (r.get('items') or r.get('links'))]  # закрыт или страница собирается скриптом
if fail:
    bdir = f'{out}/browser'; os.makedirs(bdir, exist_ok=True)
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'browser_fetch.js')
    import subprocess
    subprocess.run(['node', js, bdir] + [f"{r['n']}={r['url']}" for r in fail], timeout=120 + 75 * len(fail))
    for r in fail:
        f = f"{bdir}/{r['n']}.html"
        if os.path.exists(f) and os.path.getsize(f) > 2000:
            x = open(f).read()
            open(f"{out}/pages/{r['n']}.html", 'w').write(x)
            r['status_first'] = r.get('status'); r['status'] = 'browser'
            from_html(r, x)
json.dump(res, open(f'{out}/web_index.json', 'w'), ensure_ascii=False, indent=0)
for r in res:
    print(r['n'], r.get('status'), r.get('mode'), len(r.get('items', [])), len(r.get('links', [])), r['url'][:60])
