# Список уже виденных публикаций: все URL из прошлых обзоров (без файлов _ошибки), по одному в строке.
# Запуск: python3 seen_urls.py output/runs data/seen_urls.txt   (дописывает новые, дубликаты убирает)
# Файл передаётся 4-м аргументом в pick_candidates.py, чтобы отличать старые публикации от новых.
import sys, os, re, glob
runs, out = sys.argv[1], sys.argv[2]
seen = set(l.strip() for l in open(out, encoding='utf8')) if os.path.exists(out) else set()
for f in glob.glob(os.path.join(runs, 'обзор_*.md')):
    if f.endswith('_ошибки.md'): continue
    for u in re.findall(r'https?://[^\s)\]>"\'`]+', open(f, encoding='utf8').read()):
        seen.add(u.rstrip('.,;'))
open(out, 'w', encoding='utf8').write('\n'.join(sorted(seen)) + '\n')
print(len(seen))
