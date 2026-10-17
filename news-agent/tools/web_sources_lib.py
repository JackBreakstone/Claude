import re, html, urllib.parse

def links(base, x):
    res, seen = [], set()
    host = urllib.parse.urlparse(base).netloc.replace('www.', '')
    for href, txt in re.findall(r'(?s)<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', x):
        u = urllib.parse.urljoin(base, html.unescape(href))
        p = urllib.parse.urlparse(u)
        if p.scheme not in ('http', 'https') or host not in p.netloc: continue
        t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', txt))).strip()
        if len(t) < 25 or u in seen or p.path.count('/') < 2: continue
        seen.add(u); res.append({'url': u, 'title': t[:200]})
    return res

