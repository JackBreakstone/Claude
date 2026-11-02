"""Сбор кандидатов существующими скриптами news-agent/tools.

Скрипты не переписаны: select_sources, web_sources, pick_candidates,
tg_channel и x_feed вызываются как программы.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openpyxl import load_workbook

AGENT = Path(__file__).resolve().parents[1]
TOOLS = AGENT / "tools"
XLSX = AGENT / "data" / "Источники_новостного_агента_final_a1.xlsx"
MSK = timezone(timedelta(hours=3))
NODE_PATH = os.environ.get("NODE_PATH", "/workspace/node_modules")


def compress_nums(nums: list[int]) -> str:
    nums = sorted(set(nums))
    if not nums:
        return ""
    parts = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = n
    parts.append(str(start) if start == prev else f"{start}-{prev}")
    return ",".join(parts)


def all_numbers() -> list[int]:
    wb = load_workbook(XLSX, read_only=True, data_only=True)
    ws = wb.active
    found = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None or not row[3]:
            continue
        found.append(int(row[0]))
    return found


def parse_msk(value: str) -> datetime:
    """«2026-10-30T12:00» или «2026-10-30 12:00» — время по Москве."""
    raw = value.strip().replace("Z", "")
    if "+" in raw[10:]:
        dt = datetime.fromisoformat(raw)
        return dt.astimezone(MSK)
    raw = raw.replace("T", " ")
    if len(raw) == 16:
        raw += ":00"
    naive = datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")
    return naive.replace(tzinfo=MSK)


def fmt_period(start: datetime, end: datetime) -> str:
    a = start.astimezone(MSK)
    b = end.astimezone(MSK)
    return f"{a:%H:%M}; {a:%d.%m.%Y} - {b:%H:%M}; {b:%d.%m.%Y}"


def file_stamp(moment: datetime) -> str:
    m = moment.astimezone(MSK)
    return f"обзор_{m:%H.%M_%d.%m.%Y}"


def _run(cmd: list[str], *, cwd: Path, timeout: int, log, env=None) -> subprocess.CompletedProcess:
    log("$ " + " ".join(cmd))
    merged = os.environ.copy()
    if env:
        merged.update(env)
    if "NODE_PATH" not in merged:
        merged["NODE_PATH"] = NODE_PATH
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            timeout=timeout,
            text=True,
            capture_output=True,
            env=merged,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "ignore")
        if isinstance(err, bytes):
            err = err.decode("utf-8", "ignore")
        log(f"таймаут {timeout} с")
        return subprocess.CompletedProcess(cmd, 124, out, err or "timeout")
    if proc.stdout:
        tail = proc.stdout.strip().splitlines()[-8:]
        for line in tail:
            log(line[:240])
    if proc.returncode != 0 and proc.stderr:
        log(proc.stderr.strip().splitlines()[-1][:240])
    return proc


def _in_window(iso: str | None, start: datetime, end: datetime) -> bool:
    if not iso:
        return False
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return start.astimezone(timezone.utc) <= dt.astimezone(timezone.utc) <= end.astimezone(timezone.utc)


def collect(
    start: datetime,
    end: datetime,
    work: Path,
    *,
    sources_spec: str | None = None,
    include_x: bool = True,
    log=print,
) -> dict:
    """Возвращает candidates и errors. Сеть нужна."""
    work.mkdir(parents=True, exist_ok=True)
    raw = work / "raw"
    raw.mkdir(exist_ok=True)
    errors: list[str] = []
    spec = sources_spec.strip() if sources_spec else compress_nums(all_numbers())
    if not spec:
        raise RuntimeError("В таблице источников некого собирать")

    proc = _run(
        [sys.executable, str(TOOLS / "select_sources.py"), spec, str(raw)],
        cwd=TOOLS,
        timeout=60,
        log=log,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "select_sources не отработал")

    sources = json.loads((raw / "sources.json").read_text(encoding="utf-8"))
    by_n = {s["n"]: s for s in sources}
    log(f"источников в наборе: {len(sources)}")

    web_proc = _run(
        [sys.executable, str(TOOLS / "web_sources.py"), str(raw / "web_sources.json"), str(raw / "web")],
        cwd=TOOLS,
        timeout=300,
        log=log,
    )
    if web_proc.returncode != 0:
        errors.append("Сайты: сбор лент не закончился (" + (web_proc.stderr or "ошибка")[-180:].replace("\n", " ") + ")")

    t0 = start.astimezone(timezone.utc).isoformat()
    t1 = end.astimezone(timezone.utc).isoformat()
    candidates: list[dict] = []
    index_path = raw / "web" / "web_index.json"
    if index_path.is_file():
        pick = _run(
            [sys.executable, str(TOOLS / "pick_candidates.py"), str(raw), t0, t1],
            cwd=TOOLS,
            timeout=60,
            log=log,
        )
        if pick.returncode != 0:
            errors.append("Отбор ссылок с сайтов не закончился")
        else:
            for line in pick.stdout.splitlines():
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                src = by_n.get(item["n"], {})
                candidates.append({
                    "source_n": item["n"],
                    "source_name": src.get("name"),
                    "source_type": src.get("type"),
                    "priority": src.get("priority"),
                    "kind": "web",
                    "title": item.get("title") or "",
                    "url": item.get("url"),
                    "time": item.get("time"),
                    "via": item.get("via"),
                    "keyword": bool(item.get("kw")),
                    "lead": (item.get("desc") or "")[:700],
                    "text": None,
                })
    else:
        errors.append("Индекс сайтов не создан, веб-кандидатов нет")

    cutoff = start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    tg_file = raw / "tg.txt"
    if tg_file.is_file():
        handles = [h.strip() for h in tg_file.read_text(encoding="utf-8").splitlines() if h.strip()]
        tg_dir = raw / "tg"
        tg_dir.mkdir(exist_ok=True)
        log(f"Telegram: {len(handles)} каналов, по 6 сразу")

        def one_tg(handle: str):
            return handle, _run(
                [sys.executable, str(TOOLS / "tg_channel.py"), handle, cutoff],
                cwd=TOOLS,
                timeout=40,
                log=log,
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            tg_done = list(pool.map(one_tg, handles))
        for handle, proc in tg_done:
            if proc.returncode != 0 or not proc.stdout.strip():
                errors.append(f"Telegram {handle}: не прочитан")
                continue
            try:
                payload = json.loads(proc.stdout)
            except json.JSONDecodeError:
                errors.append(f"Telegram {handle}: ответ не разобран")
                continue
            (tg_dir / f"{handle}.json").write_text(proc.stdout, encoding="utf-8")
            src = next((s for s in sources if s.get("kind") == "tg" and handle in s.get("url", "")), {})
            for post in payload.get("posts") or []:
                if not _in_window(post.get("time"), start, end):
                    continue
                text = post.get("text") or ""
                candidates.append({
                    "source_n": src.get("n"),
                    "source_name": src.get("name") or handle,
                    "source_type": src.get("type"),
                    "priority": src.get("priority"),
                    "kind": "tg",
                    "title": text.split("\n", 1)[0][:180],
                    "url": post.get("url"),
                    "time": post.get("time"),
                    "via": "telegram",
                    "keyword": True,
                    "text": text,
                    "forwarded_from": post.get("forwarded_from"),
                })

    if include_x:
        x_file = raw / "x.txt"
        handles = [h.strip() for h in x_file.read_text(encoding="utf-8").splitlines() if h.strip()] if x_file.is_file() else []
        if handles:
            log(f"X: {len(handles)} аккаунтов, по 4 сразу, скрипт прежний")
            (raw / "x").mkdir(exist_ok=True)

            def one_x(handle: str):
                return handle, _run(
                    ["node", str(TOOLS / "x_feed.js"), handle],
                    cwd=TOOLS,
                    timeout=40,
                    log=log,
                )

            with ThreadPoolExecutor(max_workers=4) as pool:
                x_done = list(pool.map(one_x, handles))
            for handle, proc in x_done:
                if proc.returncode != 0 or not proc.stdout.strip():
                    errors.append(f"X @{handle}: не прочитан (скрипт x_feed.js без изменений)")
                    continue
                try:
                    payload = json.loads(proc.stdout)
                except json.JSONDecodeError:
                    errors.append(f"X @{handle}: ответ скрипта не разобран")
                    continue
                (raw / "x").mkdir(exist_ok=True)
                (raw / "x" / f"{handle}.json").write_text(proc.stdout, encoding="utf-8")
                for acc in payload.get("accounts") or []:
                    if acc.get("error"):
                        errors.append(f"X @{acc.get('handle')}: {str(acc['error'])[:160]}")
                    src = next((s for s in sources if s.get("kind") == "x" and acc.get("handle", "").lower() in s.get("url", "").lower()), {})
                    for post in acc.get("posts") or []:
                        if not _in_window(post.get("created_utc"), start, end):
                            continue
                        candidates.append({
                            "source_n": src.get("n"),
                            "source_name": src.get("name") or acc.get("handle"),
                            "source_type": src.get("type"),
                            "priority": src.get("priority"),
                            "kind": "x",
                            "title": (post.get("text") or "")[:180],
                            "url": post.get("url"),
                            "time": post.get("created_utc"),
                            "via": "x",
                            "keyword": True,
                            "text": post.get("text") or "",
                            "repost": post.get("repost"),
                            "text_may_be_truncated": post.get("text_may_be_truncated"),
                        })
    else:
        log("X в этом запуске пропущен")

    candidates.sort(key=lambda c: c.get("time") or "")
    log(f"кандидатов за период: {len(candidates)}")
    return {"candidates": candidates, "errors": errors, "sources": len(sources)}


HEADER = re.compile(
    r"Обзор \[(\d{2}:\d{2}); (\d{2})\.(\d{2})\.(\d{4}) - (\d{2}:\d{2}); (\d{2})\.(\d{2})\.(\d{4})\]"
)


def period_end_from_text(text: str) -> datetime | None:
    match = HEADER.search(text or "")
    if not match:
        return None
    hhmm, dd, mo, yy = match.group(5), match.group(6), match.group(7), match.group(8)
    return datetime.strptime(f"{yy}-{mo}-{dd} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=MSK)


def persons_brief() -> str:
    path = AGENT / "data" / "Справочник_персон_final_a1.xlsx"
    wb = load_workbook(path, read_only=True, data_only=True)
    lines = []
    ws = wb["Персоны"]
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not row[4]:
            continue
        lines.append(f"{row[4]} — {row[2]}, {row[1]}, ранг {row[6]}")
    extra = []
    if "Особые случаи" in wb.sheetnames:
        for row in wb["Особые случаи"].iter_rows(min_row=2, values_only=True):
            if row and row[1] and row[2]:
                extra.append(f"{row[1]}: {row[2]}")
    text = "Справочник персон:\n" + "\n".join(lines)
    if extra:
        text += "\nОсобые случаи:\n" + "\n".join(extra)
    return text


def topics_brief() -> str:
    path = AGENT / "data" / "Темы для отбора_a1.docx"
    import zipfile
    from xml.etree import ElementTree as ET

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    parts = []
    for p in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        line = "".join(t.text or "" for t in p.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")).strip()
        if line:
            parts.append(line)
    return "Темы для отбора:\n" + "\n".join(parts)[:12000]


def google_news(query: str, limit: int = 5) -> list[dict]:
    """Заголовки Google News. Без браузера."""
    import html as html_lib
    import urllib.parse
    import urllib.request

    q = urllib.parse.urlencode({"q": query, "hl": "ru", "gl": "RU", "ceid": "RU:ru"})
    req = urllib.request.Request(
        "https://news.google.com/rss/search?" + q,
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8", "ignore")
    found = []
    for item in re.findall(r"(?s)<item>.*?</item>", raw):
        title = re.search(r"<title>(.*?)</title>", item)
        link = re.search(r"<link>(.*?)</link>", item)
        if not title or not link:
            continue
        found.append({
            "title": html_lib.unescape(re.sub(r"<.*?>", "", title.group(1))),
            "url": html_lib.unescape(link.group(1)),
        })
        if len(found) >= limit:
            break
    return found

