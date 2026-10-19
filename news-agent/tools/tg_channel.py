# Read public Telegram channel web view t.me/s/<ch>, paginate back to a cutoff, print JSON
import sys, json, re, html, urllib.request, datetime
ch, cutoff = sys.argv[1], sys.argv[2]
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'}), timeout=30).read().decode('utf8','ignore')
def clean(s):
    s = re.sub(r'<br\s*/?>', '\n', s); s = re.sub(r'<[^>]+>', '', s); return html.unescape(s).strip()
posts = {}; url = f'https://t.me/s/{ch}'; stop = False
for _ in range(15):
    h = get(url)
    blocks = re.split(r'(?=<div class="tgme_widget_message_wrap)', h)
    ids = []
    for b in blocks:
        m = re.search(r'data-post="([^"]+)"', b)
        if not m: continue
        pid = m.group(1); n = int(pid.split('/')[-1]); ids.append(n)
        t = re.search(r'<time[^>]*datetime="([^"]+)"', b)
        tx = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', b, re.S)
        fwd = re.search(r'tgme_widget_message_forwarded_from_name[^>]*>(.*?)</', b, re.S)
        posts[n] = {'id': pid, 'url': 'https://t.me/' + pid, 'time': t.group(1) if t else None,
                    'text': clean(tx.group(1)) if tx else '', 'forwarded_from': clean(fwd.group(1)) if fwd else None,
                    'has_video': 'tgme_widget_message_video' in b}
    if not ids: break
    oldest = min(ids)
    if posts[oldest]['time'] and posts[oldest]['time'] < cutoff: break
    url = f'https://t.me/s/{ch}?before={oldest}'
out = [p for p in sorted(posts.values(), key=lambda p: p['time'] or '') if (p['time'] or '') >= cutoff]
print(json.dumps({'channel': ch, 'posts': out}, ensure_ascii=False, indent=1))
