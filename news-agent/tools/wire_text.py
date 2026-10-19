# Полный дословный текст заметок Reuters и AP, когда их сайты закрыты для облака (Reuters 401, AP за Cloudflare).
# U.S. News & World Report публикует ленты Reuters и AP целиком, с датлайном «(Reuters) -» / «(AP) —»
# и строкой «(Reporting by …; Editing by …)». Ищем ту же заметку там по заголовку через Google News и читаем браузером.
# Запуск: python3 wire_text.py outdir "Заголовок 1" "Заголовок 2" ...   (заголовок из ленты Google News, без « - Reuters»)
# Пишет outdir/wire_<n>.json: {query, url, title, agency, paras} или {query, error}.
import sys, os, re, json, html, subprocess, urllib.request, urllib.parse

out, heads = sys.argv[1], sys.argv[2:]
os.makedirs(out, exist_ok=True)
INVIS = re.compile('[​‌‍⁠﻿]')  # Reuters вставляет невидимые символы в текст

def gn(q):
    u = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': q, 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    x = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode('utf8', 'ignore')
    return [(html.unescape(re.search(r'<title>(.*?)</title>', it).group(1)), re.search(r'<link>(.*?)</link>', it).group(1))
            for it in re.findall(r'(?s)<item>.*?</item>', x)]

norm = lambda s: re.sub(r'[^a-z0-9 ]', '', s.lower())
JS = r'''
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim()+'/playwright');
(async()=>{const b=await chromium.launch({channel:'chromium',proxy:{server:process.env.HTTPS_PROXY},args:['--disable-blink-features=AutomationControlled']});
const ctx=await b.newContext({userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36'});
const p=await ctx.newPage(); await p.goto(process.argv[2],{waitUntil:'domcontentloaded',timeout:60000}); await p.waitForTimeout(8000);
const ps=await p.$$eval('p',x=>x.map(e=>e.innerText.trim()).filter(t=>t.length>0));
console.log(JSON.stringify({url:p.url(),title:await p.title(),paras:ps})); await b.close();})();
'''
open(os.path.join(out, '_wire.js'), 'w').write(JS)

for i, h in enumerate(heads, 1):
    h = re.sub(r'\s+-\s+(Reuters|AP News|The Associated Press)$', '', h).strip()
    r = {'query': h}
    try:
        hits = [(t, l) for t, l in gn(f'"{h}" site:usnews.com') if norm(h)[:60] in norm(t)]
        if not hits:
            r['error'] = 'копии на U.S. News нет (пока или вообще)'
        else:
            res = subprocess.run(['node', os.path.join(out, '_wire.js'), hits[0][1]], capture_output=True, text=True, timeout=120)
            d = json.loads(res.stdout.strip().splitlines()[-1])
            ps = [INVIS.sub('', p) for p in d['paras']]
            start = next((k for k, p in enumerate(ps) if re.search(r'\((Reuters|AP)\)\s*[-—]', p)), None)
            end = next((k for k, p in enumerate(ps) if re.match(r'\((Reporting|Writing|Editing)', p) or p.startswith('Tags:')), None)
            if start is None:
                r['error'] = 'на странице нет датлайна Reuters/AP: не дословная копия'
            else:
                r.update(url=d['url'], title=d['title'], agency=re.search(r'\((Reuters|AP)\)', ps[start]).group(1),
                         paras=ps[start:(end + 1 if end and ps[end].startswith('(') else end)])
    except Exception as e:
        r['error'] = str(e)[:150]
    json.dump(r, open(os.path.join(out, f'wire_{i}.json'), 'w'), ensure_ascii=False, indent=1)
    print(i, r.get('agency') or 'ОШИБКА', len(r.get('paras', [])), r.get('url') or r.get('error'))
