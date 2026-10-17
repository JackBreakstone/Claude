# Fetch article URLs (stdin), extract publish/modify time + title + paragraphs; save JSON per article
import sys, re, json, html, hashlib, urllib.request, concurrent.futures, os
OUT = sys.argv[1]
def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/141 Safari/537.36', 'Accept-Language': 'uk,en;q=0.8'})
    return urllib.request.urlopen(r, timeout=40).read().decode('utf8', 'ignore')
def meta(x, keys):
    for k in keys:
        m = re.search(r'"%s"\s*:\s*"([^"]+)"' % k, x) or re.search(r'<meta[^>]+(?:property|name|itemprop)="%s"[^>]+content="([^"]+)"' % k, x) or re.search(r'<meta[^>]+content="([^"]+)"[^>]+(?:property|name|itemprop)="%s"' % k, x)
        if m: return m.group(1)
def one(u):
    fn = os.path.join(OUT, hashlib.md5(u.encode()).hexdigest()[:12] + '.json')
    try:
        x = get(u)
    except Exception as e:
        return {'url': u, 'error': str(e)[:100]}
    title = meta(x, ['og:title', 'headline']) or ''
    pub = meta(x, ['datePublished', 'article:published_time', 'published_time', 'og:published_time', 'DC.date', 'dcterms.date', 'date', 'pubdate', 'publish-date'])
    if not pub:
        m = re.search(r'<time[^>]+datetime="([^"]+)"', x)
        pub = m.group(1) if m else None
    mod = meta(x, ['dateModified', 'article:modified_time', 'og:updated_time'])
    body = re.sub(r'(?s)<script.*?</script>|<style.*?</style>', ' ', x)
    paras = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', p))).strip() for p in re.findall(r'<p[^>]*>(.*?)</p>', body, re.S)]
    paras = [p for p in paras if len(p) > 30]
    if len(paras) < 2:  # сайты без <p> (РИА и др.): текстовые блоки div
        blocks = re.findall(r'(?s)<div[^>]+class="[^"]*(?:article__text|article-text|text)[^"]*"[^>]*>(.*?)</div>', body) or re.split(r'(?i)<br\s*/?>|</div>', body)
        paras = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', b))).strip() for b in blocks]
        paras = [p for p in paras if len(p) > 60]
    d = {'url': u, 'title': html.unescape(title), 'published': pub, 'modified': mod, 'paras': paras, 'file': fn}
    json.dump(d, open(fn, 'w'), ensure_ascii=False, indent=1)
    return {k: d[k] for k in ('url', 'title', 'published', 'modified')} | {'n': len(paras), 'file': fn}
urls = [l.strip() for l in sys.stdin if l.strip()]
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    for r in ex.map(one, urls): print(json.dumps(r, ensure_ascii=False))
