# Готовит библиотеку файлов для Пульта («Файл» над окном чтения): output/runs, output/stenogrammy, output/*.md.
# Запуск: python3 pult_lib.py outdir  (из папки news-agent/output).
# Пишет outdir/index.json (документ lib/index) и outdir/<id>-<n>.json (документы libparts/<id>-<n>, части до 150 КБ),
# а также outdir/batch<k>.json — готовые списки записей для ArtifactData batch (до 45 записей и 900 КБ на пакет).
import os, re, json, hashlib, sys, glob, datetime
S = sys.argv[1]
os.makedirs(S, exist_ok=True)
files = sorted(glob.glob('runs/*.md')) + sorted(glob.glob('stenogrammy/*.md')) + [f for f in sorted(glob.glob('*.md')) if f != 'README.md']


def key(n):
    m = re.search(r'обзор_(\d\d)\.(\d\d)_(\d\d)\.(\d\d)\.(\d{4})', n)
    if m: h, mi, d, mo, y = m.groups(); return f'{y}{mo}{d}{h}{mi}'
    m = re.search(r'обзор_24_\d\d-(\d\d)\.(\d\d)\.(\d{4})', n)
    if m: d, mo, y = m.groups(); return f'{y}{mo}{d}0900'
    m = re.search(r'(\d{4})-(\d\d)-(\d\d)', n)
    if m: return ''.join(m.groups()) + '0000'
    m = re.search(r'(\d\d)\.(\d\d)\.(\d{4})', n)
    if m: d, mo, y = m.groups(); return f'{y}{mo}{d}0000'
    return '0'


def kind(f):
    n = os.path.basename(f)
    if f.startswith('stenogrammy/'): return 'Стенограммы'
    if '_ошибки' in n: return 'Отчёты об ошибках'
    if n.startswith('обзор_24_'): return 'Обзоры за сутки'
    if n.startswith('обзор_'): return 'Обзоры'
    return 'Пилоты и пробы'


idx, writes = [], []
for f in files:
    md = open(f, encoding='utf8').read()
    fid = hashlib.sha1(f.encode()).hexdigest()[:12]
    parts, cur = [], ''
    for line in md.splitlines(keepends=True):
        if len((cur + line).encode()) > 150000: parts.append(cur); cur = ''
        cur += line
    parts.append(cur)
    for i, p in enumerate(parts):
        writes.append((f'{fid}-{i}', p))
    idx.append({'id': fid, 'name': os.path.basename(f)[:-3], 'kind': kind(f), 'sort': key(os.path.basename(f)), 'parts': len(parts), 'path': f})
idx.sort(key=lambda x: x['sort'], reverse=True)
json.dump({'files': idx, 'updatedAt': datetime.datetime.utcnow().isoformat() + 'Z'}, open(f'{S}/index.json', 'w'), ensure_ascii=False)
batches, b, sz = [], [], 0
for doc_id, md in writes:
    fn = os.path.abspath(f'{S}/{doc_id}.json'); data = json.dumps({'md': md}, ensure_ascii=False); open(fn, 'w').write(data)
    if b and (len(b) >= 45 or sz + len(data.encode()) > 900000): batches.append(b); b, sz = [], 0
    b.append({'op': 'set', 'collection': 'libparts', 'doc_id': doc_id, 'file_path': fn}); sz += len(data.encode())
batches.append(b)
for i, bb in enumerate(batches): json.dump(bb, open(f'{S}/batch{i}.json', 'w'), ensure_ascii=False)
print(len(idx), 'files', len(writes), 'parts', len(batches), 'batches')
