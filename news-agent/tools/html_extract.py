# Извлечь заголовок, время и абзацы из HTML, снятого браузером. Запуск: python3 html_extract.py file.html url > out.json
import sys, re, json, html
x = open(sys.argv[1], errors='ignore').read(); url = sys.argv[2]
def meta(keys):
    for k in keys:
        m = re.search(r'"%s"\s*:\s*"([^"]+)"' % k, x) or re.search(r'<meta[^>]+(?:property|name|itemprop)="%s"[^>]+content="([^"]+)"' % k, x) or re.search(r'<meta[^>]+content="([^"]+)"[^>]+(?:property|name|itemprop)="%s"' % k, x)
        if m: return m.group(1)
body = re.sub(r'(?s)<script.*?</script>|<style.*?</style>', ' ', x)
paras = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', p))).strip() for p in re.findall(r'(?s)<(?:p|h2|h3|li|blockquote)[^>]*>(.*?)</(?:p|h2|h3|li|blockquote)>', body)]
paras = [p for p in paras if len(p) > 25]
print(json.dumps({'url': url, 'title': html.unescape(meta(['og:title', 'headline']) or ''), 'published': meta(['datePublished', 'article:published_time']),
                  'modified': meta(['dateModified', 'article:modified_time']), 'paras': paras}, ensure_ascii=False, indent=1))
