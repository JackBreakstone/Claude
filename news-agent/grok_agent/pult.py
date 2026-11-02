"""Пульт: обзор, стенограмма YouTube, поиск по архиву.

Запуск: python3 news-agent/grok_agent/pult.py
Слушает 0.0.0.0:8080. Ключ xAI остаётся на сервере.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grok_agent.agent import RUNS, TOOLS, run_from_strings
from grok_agent.collect import AGENT, MSK, period_end_from_text
from grok_agent.prompt import TRANSCRIPT_PROMPT
from grok_agent.xai_client import chat, make_client

HOST = "0.0.0.0"
PORT = 8080
STENO = AGENT / "stenogrammy"
REPO_WEB = "https://github.com/JackBreakstone/Claude/blob/migrate-to-grok/"
NAME_OK = re.compile(
    r"^(?:обзор_\d{2}\.\d{2}_\d{2}\.\d{2}\.\d{4}(?:_2)?(?:_ошибки)?|Стенограмма_[\w.\-]+)\.md$"
)
VID = re.compile(r"(?:v=|youtu\.be/|/live/|/shorts/)([\w-]{11})")

STATE = {"running": False, "log": [], "error": None, "result": None, "kind": ""}
LOCK = threading.Lock()


def _log(line: str) -> None:
    text = str(line).rstrip()
    if not text:
        return
    with LOCK:
        STATE["log"].append(text)
        del STATE["log"][:-200]


def _busy(kind: str) -> None:
    with LOCK:
        if STATE["running"]:
            raise RuntimeError("Уже идёт другая работа")
        STATE["running"] = True
        STATE["kind"] = kind
        STATE["log"] = [f"старт {datetime.now(MSK):%H:%M} мск"]
        STATE["error"] = None
        STATE["result"] = None


def _finish(error: str | None = None, result: dict | None = None) -> None:
    with LOCK:
        STATE["running"] = False
        STATE["error"] = error
        if result:
            STATE["result"] = result


PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Пульт — файл №1</title>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root { --blue:#2f86f6; --ink:#1d2430; --muted:#667085; --line:#e4e7ee; --green:#1f8a4c; }
  * { box-sizing: border-box; }
  body { margin:0; min-height:100vh; background:#2b2f36; color:var(--ink);
    font-family: Manrope, "Segoe UI", sans-serif; }
  button, input, select { font: inherit; }
  button { cursor: pointer; }
  .desk { max-width: 1040px; margin: 0 auto; padding: 28px 18px 48px; }
  .top { display:grid; grid-template-columns: 1.15fr .85fr; gap: 16px; align-items: start; }
  .card { border-radius: 22px; padding: 18px 18px 16px; box-shadow: 0 16px 40px rgba(0,0,0,.28); }
  .agent { background: linear-gradient(#f7f8fb, #eef1f6); }
  .yt { background: #ead7c4; }
  .arch { background: #e3eadf; margin-top: 16px; }
  .view { background:#f7f8fb; margin-top: 16px; }
  h1 { font-size: 22px; margin: 0; display:flex; gap:8px; align-items:center; justify-content:center; }
  .dot { width:10px; height:10px; border-radius:50%; background:#3aa0ff; display:inline-block; }
  .sub { text-align:center; color:#596273; font-size:14px; margin: 6px 0 14px; }
  .lbl { font-size: 11px; letter-spacing:.08em; color:#7b8494; margin: 8px 0; }
  .row { display:grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  input, select { width:100%; border:1px solid var(--line); background:#fff; border-radius:12px; padding:11px 12px; color:var(--ink); }
  .chips { display:flex; gap:8px; margin-top:10px; }
  .chips button { flex:1; background:#fff; border:1px solid var(--line); border-radius:12px; padding:10px 6px; color:var(--ink); }
  .note { color:#8b93a1; font-size:12px; margin:6px 0 8px; }
  .span { margin-top:8px; }
  .go, .blue { width:100%; margin-top:12px; border:0; border-radius:12px; padding:13px 14px; background:var(--blue); color:#fff; font-weight:700; }
  .go:disabled, .blue:disabled { opacity:.55; cursor:wait; }
  .status { margin-top:10px; background:#fff; border:1px solid var(--line); border-radius:12px; padding:10px 12px; color:var(--green); min-height:42px; }
  h2 { margin:0 0 10px; font-size:20px; display:flex; gap:8px; align-items:center; }
  .filebar { display:flex; gap:10px; align-items:center; }
  .filebar select { flex:1; }
  .meta { display:flex; justify-content:space-between; gap:12px; margin:12px 0; font-size:14px; }
  .meta a { color:#1a5fb4; }
  .sheet { background:#fff; border:1px solid var(--line); border-radius:14px; padding:16px 18px 22px; min-height:180px; }
  .sheet h3 { margin: 14px 0 6px; }
  .sheet p { margin: 0 0 8px; line-height:1.45; }
  .log { margin-top:8px; color:#5c6573; font-size:12px; white-space:pre-wrap; }
  @media (max-width: 800px) { .top { grid-template-columns: 1fr; } .chips { flex-wrap:wrap; } }
</style>
</head>
<body>
<div class="desk">
  <div class="top">
    <section class="card agent">
      <h1><span class="dot"></span> Новостной агент</h1>
      <p class="sub">Заявления европейских официальных лиц<br>о ситуации вокруг Украины</p>
      <div class="lbl">ПЕРИОД ПОИСКА · МСК</div>
      <div class="row">
        <div><div class="lbl">С</div><input id="start" type="datetime-local" required></div>
        <div><div class="lbl">ПО</div><input id="end" type="datetime-local" required></div>
      </div>
      <div class="chips">
        <button type="button" data-h="1">1 час</button>
        <button type="button" data-h="3">3 часа</button>
        <button type="button" data-h="8">8 часов</button>
        <button type="button" id="prev">С прошлого<br>обзора*</button>
      </div>
      <p class="note">* с конца периода предыдущего обзора</p>
      <input id="span" class="span" readonly>
      <button class="go" id="go" type="button">Запустить агента</button>
      <div class="status" id="status">Ожидание</div>
      <div class="log" id="log"></div>
    </section>
    <div>
      <section class="card yt">
        <div class="lbl">ССЫЛКА НА ВИДЕО</div>
        <input id="video" placeholder="https://www.youtube.com/watch?v=...">
        <button class="blue" id="sten" type="button">Стенограмма из видео с субтитрами</button>
      </section>
      <section class="card arch">
        <h2><span class="dot"></span> Архивариус</h2>
        <input id="q" placeholder="Слова или тема: санкции Венгрия, T-3.15">
        <button class="blue" id="find" type="button">Найти в архиве</button>
      </section>
    </div>
  </div>
  <section class="card view">
    <div class="filebar">
      <span class="lbl" style="margin:0">ФАЙЛ</span>
      <select id="file"></select>
    </div>
    <div class="meta"><strong id="fname"></strong><span id="fmeta"></span></div>
    <div class="sheet" id="sheet"></div>
  </section>
</div>
<script>
const $ = (id) => document.getElementById(id);
function pad(n){ return String(n).padStart(2,"0"); }
function mskValue(date){
  const t = new Date(date.getTime() + 3*3600000);
  return t.getUTCFullYear()+"-"+pad(t.getUTCMonth()+1)+"-"+pad(t.getUTCDate())+"T"+pad(t.getUTCHours())+":"+pad(t.getUTCMinutes());
}
function setEndNow(){ $("end").value = mskValue(new Date()); }
function setHours(h){ setEndNow(); $("start").value = mskValue(new Date(Date.now()-h*3600000)); paintSpan(); }
function paintSpan(){
  const a = $("start").value, b = $("end").value;
  if (!a || !b) return;
  const hours = (new Date(b) - new Date(a)) / 3600000;
  const fmt = (v) => v.slice(8,10)+"."+v.slice(5,7)+"."+v.slice(0,4)+" "+v.slice(11,16);
  $("span").value = fmt(a)+" — "+fmt(b)+" мск · "+(hours>0?hours.toFixed(1):"?")+" ч";
}
document.querySelectorAll("[data-h]").forEach((btn) => btn.onclick = () => setHours(Number(btn.dataset.h)));
$("start").onchange = paintSpan; $("end").onchange = paintSpan;
setHours(8);
$("prev").onclick = async () => {
  const res = await fetch("/api/last");
  const data = await res.json();
  if (!data.start) { $("status").textContent = data.error || "Прошлого обзора нет"; return; }
  $("start").value = data.start; setEndNow(); paintSpan();
};
function esc(s){ return s.replace(/[&<>]/g, (c) => ({"&":"&","<":"<",">":">"}[c])); }
function render(md){
  return md.split("\n").map((line) => {
    if (line.startsWith("### ")) return "<h3>"+esc(line.slice(4))+"</h3>";
    if (line.startsWith("## ")) return "<h3>"+esc(line.slice(3))+"</h3>";
    if (line.startsWith("# ")) return "<h3>"+esc(line.slice(2))+"</h3>";
    if (!line.trim()) return "";
    return "<p>"+esc(line)+"</p>";
  }).join("");
}
async function show(name){
  if (!name) return;
  const res = await fetch("/api/file?name="+encodeURIComponent(name));
  const data = await res.json();
  if (!data.text) { $("sheet").textContent = data.error || ""; return; }
  $("fname").textContent = name.replace(/\.md$/, "").replaceAll("_", " ");
  const link = data.github ? '<a href="'+data.github+'" target="_blank" rel="noreferrer">на GitHub</a>' : "";
  $("fmeta").innerHTML = (data.period || "") + (link ? " "+link : "");
  $("sheet").innerHTML = render(data.text);
}
async function loadFiles(prefer){
  const res = await fetch("/api/files");
  const data = await res.json();
  const sel = $("file");
  sel.innerHTML = "";
  const first = document.createElement("option");
  first.textContent = "Последний файл (обзор или стенограмма)";
  first.value = "";
  sel.appendChild(first);
  (data.files || []).forEach((item) => {
    const opt = document.createElement("option");
    opt.value = item.name; opt.textContent = item.name;
    sel.appendChild(opt);
  });
  const name = prefer || (data.files[0] && data.files[0].name) || "";
  if (name) { sel.value = name; show(name); }
}
$("file").onchange = () => show($("file").value);
$("go").onclick = async () => {
  $("go").disabled = true;
  $("status").textContent = "Идёт сбор…";
  const res = await fetch("/api/run", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({start:$("start").value, end:$("end").value})});
  const data = await res.json();
  if (!data.ok) { $("status").textContent = data.error || "Не запустилось"; $("go").disabled = false; }
};
$("sten").onclick = async () => {
  $("sten").disabled = true;
  $("status").textContent = "Снимаю субтитры…";
  const res = await fetch("/api/transcript", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({url:$("video").value.trim()})});
  const data = await res.json();
  if (!data.ok) { $("status").textContent = data.error || "Субтитров нет"; $("sten").disabled = false; }
};
$("find").onclick = async () => {
  const res = await fetch("/api/search", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({q:$("q").value.trim()})});
  const data = await res.json();
  $("fname").textContent = "Архив";
  $("fmeta").textContent = (data.hits || []).length + " совпадений";
  $("sheet").innerHTML = (data.hits || []).map((hit) =>
    "<h3>"+esc(hit.file)+"</h3>"+render(hit.chunk)).join("") || "<p>Ничего не нашёл</p>";
};
let seen = "";
async function poll(){
  const res = await fetch("/api/status");
  const data = await res.json();
  $("go").disabled = data.running && data.kind === "обзор";
  $("sten").disabled = data.running && data.kind === "стенограмма";
  $("log").textContent = (data.log || []).slice(-4).join("\n");
  if (data.error) $("status").textContent = data.error;
  else if (data.running) $("status").textContent = data.kind === "стенограмма" ? "Снимаю субтитры…" : "Идёт сбор…";
  const name = data.result && data.result.name;
  if (name && name !== seen) {
    seen = name;
    $("status").textContent = "Готово: " + name.replace(/\.md$/, "");
    loadFiles(name);
  }
}
loadFiles();
setInterval(poll, 1500);
</script>
</body>
</html>
"""


def _state() -> dict:
    with LOCK:
        return {
            "running": STATE["running"],
            "kind": STATE["kind"],
            "log": list(STATE["log"]),
            "error": STATE["error"],
            "result": STATE["result"],
        }


def _safe(name: str) -> Path | None:
    if not NAME_OK.fullmatch(name):
        return None
    folder = STENO if name.startswith("Стенограмма_") else RUNS
    path = folder / name
    return path if path.is_file() else None


def _github(name: str) -> str:
    folder = "news-agent/stenogrammy/" if name.startswith("Стенограмма_") else "news-agent/output/runs/"
    return REPO_WEB + folder + name


def _files() -> list[dict]:
    found = []
    for folder in (RUNS, STENO):
        if not folder.is_dir():
            continue
        for path in folder.glob("*.md"):
            if not NAME_OK.fullmatch(path.name) or path.name.endswith("_ошибки.md"):
                continue
            found.append(path)
    found.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    items = []
    for path in found[:40]:
        head = path.read_text(encoding="utf-8", errors="ignore")[:400]
        end = period_end_from_text(head)
        items.append({
            "name": path.name,
            "period": end.strftime("%d.%m.%Y %H:%M мск") if end else "",
            "github": _github(path.name),
        })
    return items


def _search(query: str) -> list[dict]:
    words = [part for part in re.split(r"\s+", query.strip()) if part]
    if not words:
        return []
    hits = []
    for folder in (RUNS, STENO):
        if not folder.is_dir():
            continue
        for path in folder.glob("*.md"):
            if path.name.endswith("_ошибки.md"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for chunk in re.split(r"\n(?=#{1,3} )", text):
                low = chunk.lower()
                if all(word.lower() in low for word in words):
                    hits.append({"file": path.name, "chunk": chunk.strip()[:1400]})
                    if len(hits) >= 30:
                        return hits
    return hits


def _start_review(payload: dict) -> None:
    start = payload.get("start") or ""
    end = payload.get("end") or ""
    if not start or not end:
        raise RuntimeError("Нужны начало и конец периода")
    _busy("обзор")

    def job():
        try:
            result = run_from_strings(start, end, sources_spec=None, include_x=True, log=_log)
            _finish(result={"name": result["stamp"] + ".md", "candidates": result["candidates"]})
        except Exception as exc:
            _log("ошибка: " + str(exc))
            _finish(error=str(exc))

    threading.Thread(target=job, daemon=True).start()


def _start_transcript(url: str) -> None:
    if not VID.search(url):
        raise RuntimeError("Нужна ссылка на ролик YouTube")
    _busy("стенограмма")

    def job():
        try:
            raw = STENO / "raw"
            raw.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "yt_transcript.py"), url, "-", str(raw)],
                text=True, capture_output=True, timeout=180,
            )
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout or "стенограмма отсутствует").strip().splitlines()
                raise RuntimeError(tail[-1][:240])
            vid = VID.search(url).group(1)
            data = json.loads((raw / f"{vid}.transcript.json").read_text(encoding="utf-8"))
            original = "\n".join(seg.get("text", "") for seg in data.get("segments") or [])
            note = ""
            if len(original) > 14000:
                original = original[:14000]
                note = "\n\nСубтитры длинные, в этот файл вошла только первая часть."
            client = make_client()
            response = chat(client, [
                {"role": "system", "content": TRANSCRIPT_PROMPT},
                {"role": "user", "content": json.dumps(data.get("meta") or {}, ensure_ascii=False) + "\n\n" + original},
            ], tools=[], max_tokens=8000)
            text = (response.choices[0].message.content or "").strip() + note
            STENO.mkdir(parents=True, exist_ok=True)
            name = f"Стенограмма_{vid}.md"
            (STENO / name).write_text(text + "\n", encoding="utf-8")
            _log("записана " + name)
            _finish(result={"name": name})
        except Exception as exc:
            _log("ошибка: " + str(exc))
            _finish(error=str(exc))

    threading.Thread(target=job, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            raw = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/api/status":
            self._json(200, _state())
            return
        if parsed.path == "/api/files":
            self._json(200, {"files": _files()})
            return
        if parsed.path == "/api/last":
            for item in _files():
                if not item["name"].startswith("обзор_"):
                    continue
                path = RUNS / item["name"]
                end = period_end_from_text(path.read_text(encoding="utf-8", errors="ignore")[:800])
                if end:
                    self._json(200, {"start": end.strftime("%Y-%m-%dT%H:%M")})
                    return
            self._json(200, {"start": None, "error": "В шапках обзоров нет конца периода"})
            return
        if parsed.path == "/api/file":
            name = parse_qs(parsed.query).get("name", [""])[0]
            path = _safe(name)
            if path is None:
                self._json(404, {"error": "нет такого файла"})
                return
            text = path.read_text(encoding="utf-8")
            end = period_end_from_text(text[:800])
            self._json(200, {
                "name": name,
                "text": text,
                "period": end.strftime("%d.%m.%Y %H:%M мск") if end else "",
                "github": _github(name),
            })
            return
        self._json(404, {"error": "нет такой страницы"})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        if length > 100_000:
            self._json(400, {"error": "слишком большой запрос"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if path == "/api/run":
                _start_review(payload)
            elif path == "/api/transcript":
                _start_transcript((payload.get("url") or "").strip())
            elif path == "/api/search":
                self._json(200, {"hits": _search(payload.get("q") or "")})
                return
            else:
                self._json(404, {"error": "нет такой страницы"})
                return
        except Exception as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        self._json(200, {"ok": True})


def main() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"пульт слушает {HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
