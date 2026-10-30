"""Пульт: период по Москве → файл №1.

Запуск: python3 news-agent/grok_agent/pult.py
Слушает 0.0.0.0:8080. Ключ xAI остаётся на сервере.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grok_agent.agent import RUNS, run_from_strings
from grok_agent.collect import MSK

HOST = "0.0.0.0"
PORT = 8080
NAME_OK = re.compile(r"^обзор_\d{2}\.\d{2}_\d{2}\.\d{2}\.\d{4}(?:_2)?(?:_ошибки)?\.md$")

STATE = {
    "running": False,
    "log": [],
    "error": None,
    "result": None,
}
LOCK = threading.Lock()


def _log(line: str) -> None:
    text = str(line).rstrip()
    if not text:
        return
    with LOCK:
        STATE["log"].append(text)
        del STATE["log"][:-200]


PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Пульт — файл №1</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Literata:opsz,wght@7..72,560;7..72,700&family=Manrope:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root {
    --ink: #1c1915;
    --muted: #5e564c;
    --paper: #f6f1e7;
    --sheet: #fffdf8;
    --line: #d9cfc0;
    --stamp: #8d1e1e;
    --stamp-ink: #fff8f2;
    --ok: #1d5c40;
    --shadow: 0 18px 50px rgba(48, 32, 14, 0.08);
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    min-height: 100vh;
    color: var(--ink);
    background:
      radial-gradient(1200px 500px at 10% -10%, #f3e2c8 0%, transparent 55%),
      linear-gradient(180deg, #efe6d8 0%, var(--paper) 280px);
    font-family: Manrope, "Segoe UI", sans-serif;
  }
  button, input { font: inherit; }
  button { cursor: pointer; }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 28px 20px 64px; }
  header { display: flex; justify-content: space-between; gap: 16px; align-items: flex-end; margin-bottom: 22px; }
  .mark { font-family: Literata, Georgia, serif; font-size: 42px; line-height: 0.95; letter-spacing: -0.04em; margin: 0; }
  .mark span { color: var(--stamp); }
  .lede { margin: 8px 0 0; max-width: 46ch; color: var(--muted); font-size: 15px; }
  .clock { font-variant-numeric: tabular-nums; color: var(--muted); font-size: 13px; text-align: right; }
  .grid { display: grid; grid-template-columns: 340px 1fr; gap: 18px; align-items: start; }
  .card {
    background: var(--sheet);
    border: 1px solid var(--line);
    border-radius: 18px;
    box-shadow: var(--shadow);
  }
  form { padding: 18px; }
  label { display: block; font-size: 12px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); margin: 12px 0 6px; }
  input[type="datetime-local"], input[type="text"] {
    width: 100%;
    border: 1px solid var(--line);
    background: #fff;
    border-radius: 10px;
    padding: 12px 12px;
    color: var(--ink);
  }
  .check { display: flex; gap: 8px; align-items: center; margin-top: 14px; text-transform: none; letter-spacing: 0; font-size: 14px; color: var(--ink); }
  .check input { width: 18px; height: 18px; }
  button.run {
    width: 100%;
    margin-top: 16px;
    border: 0;
    border-radius: 999px;
    padding: 14px 16px;
    background: var(--stamp);
    color: var(--stamp-ink);
    font-weight: 600;
  }
  button.run:disabled { opacity: 0.55; cursor: wait; }
  .hint { margin: 12px 0 0; color: var(--muted); font-size: 13px; line-height: 1.45; }
  .stage { padding: 18px 18px 8px; }
  .stage h2 { font-family: Literata, Georgia, serif; font-size: 28px; margin: 0 0 6px; letter-spacing: -0.03em; }
  .meta { color: var(--muted); font-size: 13px; margin: 0 0 12px; }
  pre.file {
    margin: 0;
    padding: 0 18px 18px;
    white-space: pre-wrap;
    font-family: "Iowan Old Style", Palatino, Literata, serif;
    font-size: 16px;
    line-height: 1.45;
  }
  .log {
    margin-top: 18px;
    padding: 14px 16px;
    border-radius: 14px;
    background: #241f1b;
    color: #f3eadf;
    font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
    font-size: 12px;
    line-height: 1.5;
    min-height: 88px;
    max-height: 220px;
    overflow: auto;
  }
  .err { color: #ffb4a8; }
  .files { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 18px 18px; }
  .files a, .files button.link {
    border: 1px solid var(--line);
    background: transparent;
    color: var(--ink);
    border-radius: 999px;
    padding: 6px 10px;
    text-decoration: none;
    font-size: 13px;
  }
  @media (max-width: 800px) {
    .grid { grid-template-columns: 1fr; }
    .mark { font-size: 34px; }
    header { flex-direction: column; align-items: flex-start; }
    .clock { text-align: left; }
  }
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1 class="mark">Пульт <span>№1</span></h1>
        <p class="lede">Обзор высказываний за период. Время везде московское. Сначала источники, потом Grok, на выходе файл №1.</p>
      </div>
      <div class="clock" id="clock">считаю московское время…</div>
    </header>
    <div class="grid">
      <section class="card">
        <form id="form">
          <label for="start">Начало периода</label>
          <input id="start" name="start" type="datetime-local" required>
          <label for="end">Конец периода</label>
          <input id="end" name="end" type="datetime-local" required>
          <label for="sources">Номера источников, если не весь приоритет 1</label>
          <input id="sources" name="sources" type="text" placeholder="например 1,3,58" inputmode="text" autocomplete="off">
          <label class="check"><input id="x" name="x" type="checkbox" checked> Читать X тем же скриптом, что раньше</label>
          <button class="run" id="go" type="submit">Собрать обзор</button>
          <p class="hint">Приоритет 1 — это 27 сайтов, 9 каналов Telegram и 40 аккаунтов X. X самый медленный. Запуск тратит квоту xAI, сам с пульта не стартует.</p>
        </form>
      </section>
      <section class="card">
        <div class="stage">
          <h2 id="title">Обзора этого запуска ещё нет</h2>
          <p class="meta" id="meta">Когда файл будет готов, он появится здесь и в папке output/runs.</p>
        </div>
        <div class="files" id="files"></div>
        <pre class="file" id="body"></pre>
        <div class="log" id="log">Журнал пуст.</div>
      </section>
    </div>
  </div>
<script>
const $ = (id) => document.getElementById(id);
function pad(n) { return String(n).padStart(2, "0"); }
function msk(date) {
  const t = new Date(date.getTime() + 3 * 3600 * 1000);
  return t.getUTCFullYear() + "-" + pad(t.getUTCMonth() + 1) + "-" + pad(t.getUTCDate())
    + "T" + pad(t.getUTCHours()) + ":" + pad(t.getUTCMinutes());
}
function tick() {
  const t = new Date(Date.now() + 3 * 3600 * 1000);
  $("clock").textContent = "Москва " + pad(t.getUTCHours()) + ":" + pad(t.getUTCMinutes());
}
const now = new Date();
$("end").value = msk(now);
$("start").value = msk(new Date(now.getTime() - 6 * 3600 * 1000));
tick();
setInterval(tick, 30000);

let shown = "";
async function refresh() {
  const res = await fetch("/api/status");
  const data = await res.json();
  $("go").disabled = data.running;
  $("go").textContent = data.running ? "Идёт сбор…" : "Собрать обзор";
  $("log").textContent = (data.log || []).join("\\n") || "Журнал пуст.";
  $("log").scrollTop = $("log").scrollHeight;
  if (data.error) {
    $("meta").textContent = data.error;
    $("meta").className = "meta err";
  }
  if (data.result && data.result.stamp !== shown) {
    shown = data.result.stamp;
    const file = await fetch("/api/file?name=" + encodeURIComponent(data.result.stamp + ".md"));
    const payload = await file.json();
    $("title").textContent = data.result.stamp + ".md";
    $("meta").textContent = "Кандидатов: " + data.result.candidates + " · прочитано статей: " + data.result.reads;
    $("body").textContent = payload.text || "";
    $("files").innerHTML = "";
    for (const name of [data.result.stamp + ".md", data.result.stamp + "_ошибки.md"]) {
      const a = document.createElement("a");
      a.href = "/api/file?name=" + encodeURIComponent(name) + "&download=1";
      a.textContent = name;
      $("files").appendChild(a);
    }
  }
}
$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("go").disabled = true;
  shown = "";
  $("title").textContent = "Собираю…";
  $("body").textContent = "";
  $("meta").textContent = "Можно не закрывать страницу. Журнал обновляется сам.";
  const body = {
    start: $("start").value,
    end: $("end").value,
    sources: $("sources").value.trim(),
    include_x: $("x").checked
  };
  const res = await fetch("/api/run", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const data = await res.json();
  if (!data.ok) {
    $("meta").textContent = data.error || "Не запустилось";
    $("go").disabled = false;
  }
});
refresh();
setInterval(refresh, 1500);
fetch("/api/recent").then((res) => res.json()).then(async (data) => {
  const name = (data.files || [])[0];
  if (!name || shown) return;
  const file = await fetch("/api/file?name=" + encodeURIComponent(name));
  const payload = await file.json();
  if (!payload.text || shown) return;
  shown = name.replace(/\\.md$/, "");
  $("title").textContent = name;
  $("meta").textContent = "Последний сохранённый обзор";
  $("body").textContent = payload.text;
});
</script>
</body>
</html>
"""


def _recent() -> list[str]:
    if not RUNS.is_dir():
        return []
    paths = [
        path
        for path in RUNS.glob("обзор_*.md")
        if path.is_file() and not path.name.endswith("_ошибки.md") and NAME_OK.fullmatch(path.name)
    ]
    paths.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return [path.name for path in paths[:8]]
    with LOCK:
        return {
            "running": STATE["running"],
            "log": list(STATE["log"]),
            "error": STATE["error"],
            "result": STATE["result"],
        }


def _start(payload: dict) -> None:
    start = payload.get("start") or ""
    end = payload.get("end") or ""
    sources = (payload.get("sources") or "").strip()
    include_x = bool(payload.get("include_x", True))
    if sources and not re.fullmatch(r"[0-9,\-\s;]+", sources):
        raise RuntimeError("Номера источников: только цифры, запятые и диапазоны")

    def job():
        try:
            result = run_from_strings(start, end, sources_spec=sources or None, include_x=include_x, log=_log)
            with LOCK:
                STATE["result"] = {
                    "stamp": result["stamp"],
                    "candidates": result["candidates"],
                    "reads": result["reads"],
                }
                STATE["error"] = None
        except Exception as exc:
            _log("ошибка: " + str(exc))
            with LOCK:
                STATE["error"] = str(exc)
        finally:
            with LOCK:
                STATE["running"] = False

    with LOCK:
        if STATE["running"]:
            raise RuntimeError("Уже идёт другой обзор")
        STATE["running"] = True
        STATE["log"] = [f"старт {datetime.now(MSK):%H:%M} мск"]
        STATE["error"] = None
        STATE["result"] = None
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
        if parsed.path == "/api/recent":
            self._json(200, {"files": _recent()})
            return
        if parsed.path == "/api/file":
            name = parse_qs(parsed.query).get("name", [""])[0]
            if not NAME_OK.fullmatch(name):
                self._json(400, {"error": "нет такого файла"})
                return
            path = RUNS / name
            if not path.is_file():
                self._json(404, {"error": "файл ещё не записан"})
                return
            text = path.read_text(encoding="utf-8")
            download = parse_qs(parsed.query).get("download", ["0"])[0] == "1"
            if download:
                raw = text.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/markdown; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self._json(200, {"name": name, "text": text})
            return
        self._json(404, {"error": "нет такой страницы"})

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            self._json(404, {"error": "нет такой страницы"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > 100_000:
            self._json(400, {"error": "слишком большой запрос"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            _start(payload)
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
