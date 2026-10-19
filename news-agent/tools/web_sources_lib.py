import re, html, urllib.parse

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

