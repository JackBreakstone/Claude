# Готовит библиотеку файлов для Пульта (список «Файл» и Архивариус): только обзоры (output/runs, без _ошибки) и стенограммы (output/stenogrammy).
# Запуск: python3 pult_lib.py outdir  (из папки news-agent/output).
# Пишет outdir/index.json (документ lib/index) и outdir/<id>-<n>.json (документы libparts/<id>-<n>, части до 150 КБ),
# а также outdir/batch<k>.json — готовые списки записей для ArtifactData batch (до 45 записей и 900 КБ на пакет).
import os, json, hashlib, sys, glob, datetime
S = sys.argv[1]
os.makedirs(S, exist_ok=True)
files = [f for f in glob.glob('runs/обзор_*.md') if '_ошибки' not in f] + glob.glob('stenogrammy/*.md')


def saved(f):
    # Время сохранения: первый коммит файла в git; если файл ещё не в git — время изменения на диске
    t = os.popen(f'git log --diff-filter=A --format=%cI -- "{f}" | tail -1').read().strip()
    return t and datetime.datetime.fromisoformat(t).astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') or \
        datetime.datetime.fromtimestamp(os.path.getmtime(f), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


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
    idx.append({'id': fid, 'name': os.path.basename(f)[:-3], 'sort': saved(f), 'parts': len(parts), 'path': f})
idx.sort(key=lambda x: x['sort'], reverse=True)  # по времени сохранения, новейшие сверху
json.dump({'files': idx, 'updatedAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, open(f'{S}/index.json', 'w'), ensure_ascii=False)
batches, b, sz = [], [], 0
for doc_id, md in writes:
    fn = os.path.abspath(f'{S}/{doc_id}.json'); data = json.dumps({'md': md}, ensure_ascii=False); open(fn, 'w').write(data)
    if b and (len(b) >= 45 or sz + len(data.encode()) > 900000): batches.append(b); b, sz = [], 0
    b.append({'op': 'set', 'collection': 'libparts', 'doc_id': doc_id, 'file_path': fn}); sz += len(data.encode())
batches.append(b)
for i, bb in enumerate(batches): json.dump(bb, open(f'{S}/batch{i}.json', 'w'), ensure_ascii=False)
print(len(idx), 'files', len(writes), 'parts', len(batches), 'batches')
