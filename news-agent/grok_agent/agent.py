"""Цикл: кандидаты → инструменты Grok → файл №1."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_NEWS = Path(__file__).resolve().parents[1]
if str(_NEWS) not in sys.path:
    sys.path.insert(0, str(_NEWS))

from grok_agent.collect import (
    AGENT,
    MSK,
    TOOLS,
    collect,
    file_stamp,
    fmt_period,
    google_news,
    parse_msk,
    persons_brief,
    topics_brief,
)
from grok_agent.prompt import SYSTEM_PROMPT, user_task
from grok_agent.xai_client import chat, make_client, model_name

RUNS = AGENT / "output" / "runs"
WORK = AGENT / "output" / "work"
MAX_READS = 24
MAX_STEPS = 16
PREVIEW = 40

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_candidates",
            "description": "Кандидаты, собранные скриптами за период. Это ещё не отбор по правилам.",
            "parameters": {
                "type": "object",
                "properties": {"offset": {"type": "integer", "description": "С какой карточки продолжить. Первый вызов — 0."}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_article",
            "description": "Текст материала по URL из списка кандидатов. Для X и Telegram текст уже в карточке.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_original",
            "description": "Поиск первоисточника в Google News. Только для пересказа или закрытого текста.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Заголовок материала"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_review",
            "description": "Записать файл №1. Вызвать один раз, когда обзор готов.",
            "parameters": {
                "type": "object",
                "properties": {
                    "markdown": {"type": "string", "description": "Полный текст файла №1"},
                    "notes": {"type": "string", "description": "Сомнения и не вошедшее, коротко. Можно пустую строку."},
                },
                "required": ["markdown", "notes"],
            },
        },
    },
]


def _public_candidate(item: dict, index: int) -> dict:
    text = item.get("text") or ""
    card = {
        "n": index,
        "source": item.get("source_name"),
        "priority": item.get("priority"),
        "kind": item.get("kind"),
        "time": item.get("time"),
        "title": item.get("title"),
        "url": item.get("url"),
        "keyword": item.get("keyword"),
    }
    if item.get("repost"):
        card["repost"] = True
    if item.get("forwarded_from"):
        card["forwarded_from"] = item["forwarded_from"]
    if text:
        card["text_preview"] = text[:700]
        card["text_truncated"] = len(text) > 700
    if item.get("lead"):
        card["lead"] = item["lead"][:700]
    return card


def _read_article(url: str, candidates: list[dict], art_dir: Path) -> dict:
    for item in candidates:
        if item.get("url") == url and item.get("text"):
            return {"url": url, "title": item.get("title"), "time": item.get("time"), "text": item["text"][:8000]}
    art_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "media_articles.py"), str(art_dir)],
        input=url + "\n",
        text=True,
        capture_output=True,
        timeout=90,
        cwd=TOOLS,
    )
    if not proc.stdout.strip():
        return {"url": url, "error": (proc.stderr or "текст не получен")[:300]}
    try:
        meta = json.loads(proc.stdout.strip().splitlines()[-1])
    except json.JSONDecodeError:
        return {"url": url, "error": "ответ сборщика не разобран"}
    if meta.get("error"):
        return {"url": url, "error": meta["error"]}
    path = meta.get("file")
    if not path or not Path(path).is_file():
        return {"url": url, "error": "файл статьи не найден", "title": meta.get("title")}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    paras = [p for p in (data.get("paras") or []) if "Skip to content" not in p[:80] and not p.startswith("BBC Homepage")]
    text = "\n\n".join(paras)[:8000]
    lead = ""
    for item in candidates:
        if item.get("url") == url and item.get("lead"):
            lead = item["lead"]
            break
    if not text and lead:
        text = lead
    return {
        "url": url,
        "title": data.get("title"),
        "published": data.get("published"),
        "modified": data.get("modified"),
        "text": text,
        "lead": lead,
    }


def _dispatch(name: str, raw_args: str, ctx: dict) -> dict:
    try:
        args = json.loads(raw_args or "{}")
    except json.JSONDecodeError:
        return {"error": "аргументы инструмента не разобраны"}
    if name == "get_candidates":
        offset = int(args.get("offset") or 0)
        items = ctx["candidates"][offset:offset + PREVIEW]
        nxt = offset + len(items)
        return {
            "shown": len(items),
            "offset": offset,
            "next_offset": nxt if nxt < len(ctx["candidates"]) else None,
            "total": len(ctx["candidates"]),
            "note": "Все кандидаты периода, без отсева по заголовку. Листай next_offset, пока он не null.",
            "candidates": [_public_candidate(item, i) for i, item in enumerate(items, offset + 1)],
        }
    if name == "read_article":
        ctx["reads"] += 1
        if ctx["reads"] > MAX_READS:
            return {"error": f"Лимит {MAX_READS} чтений. Вызывай submit_review с тем, что уже прочитано."}
        url = (args.get("url") or "").strip()
        if not url:
            return {"error": "нужен url"}
        return _read_article(url, ctx["candidates"], ctx["art_dir"])
    if name == "find_original":
        query = (args.get("query") or "").strip()
        if not query:
            return {"error": "нужен заголовок"}
        try:
            hits = google_news(query)
        except Exception as exc:
            return {"error": "Google News не ответил", "detail": str(exc)[:160]}
        return {"query": query, "hits": hits}
    if name == "submit_review":
        ctx["submitted"] = {
            "markdown": args.get("markdown") or "",
            "notes": args.get("notes") or "",
        }
        return {"ok": True}
    return {"error": f"неизвестный инструмент {name}"}


def _message_dict(message) -> dict:
    if isinstance(message, dict):
        return message
    data = message.model_dump(exclude_none=True)
    # SDK кладёт лишние поля, API принимает role, content, tool_calls.
    clean = {"role": data.get("role", "assistant")}
    if data.get("content") is not None:
        clean["content"] = data["content"]
    if data.get("tool_calls"):
        clean["tool_calls"] = data["tool_calls"]
    return clean


def write_outputs(start: datetime, end: datetime, markdown: str, notes: str, collection_errors: list[str], log) -> dict:
    RUNS.mkdir(parents=True, exist_ok=True)
    stamp = file_stamp(datetime.now(MSK))
    review_path = RUNS / f"{stamp}.md"
    if review_path.exists():
        stamp += "_2"
        review_path = RUNS / f"{stamp}.md"
    errors_path = RUNS / f"{stamp}_ошибки.md"
    text = markdown.strip()
    if not text.startswith("#"):
        text = "# " + text
    review_path.write_text(text + "\n", encoding="utf-8")

    period = fmt_period(start, end)
    lines = [
        f"# Отчёт об ошибках к {stamp}",
        "",
        f"**Обзорный период:** {period}. Модель: {model_name()}.",
        "",
        "## Не прочиталось",
        "",
    ]
    if collection_errors:
        lines.extend(f"- {item}" for item in collection_errors)
    else:
        lines.append("- Нет.")
    lines.extend(["", "## Заметки модели", ""])
    lines.append(notes.strip() or "—")
    lines.append("")
    errors_path.write_text("\n".join(lines), encoding="utf-8")
    log(f"записан {review_path.name}")
    return {"review": str(review_path), "errors": str(errors_path), "stamp": stamp}


def run_review(
    start: datetime,
    end: datetime,
    *,
    sources_spec: str | None = None,
    include_x: bool = True,
    log=print,
    complete=None,
) -> dict:
    if end <= start:
        raise RuntimeError("Конец периода должен быть позже начала")
    run_id = datetime.now(MSK).strftime("%Y%m%d_%H%M%S")
    work = WORK / run_id
    log(f"период {fmt_period(start, end)}")
    gathered = collect(start, end, work, sources_spec=sources_spec, include_x=include_x, log=log)
    candidates = gathered["candidates"]
    ctx = {
        "candidates": candidates,
        "reads": 0,
        "submitted": None,
        "art_dir": work / "art",
    }
    reference = persons_brief() + "\n\n" + topics_brief()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_task(fmt_period(start, end), len(candidates), reference)},
    ]
    if complete is None:
        client = make_client()

        def complete(msgs, tools):
            response = chat(client, msgs, tools)
            return response.choices[0].message

    for step in range(MAX_STEPS):
        log(f"запрос к модели, шаг {step + 1}")
        message = complete(messages, TOOLS_SCHEMA)
        messages.append(_message_dict(message))
        if isinstance(message, dict):
            tool_calls = message.get("tool_calls")
            content = message.get("content") or ""
        else:
            tool_calls = message.tool_calls
            content = message.content or ""
        if not tool_calls:
            if content.strip():
                ctx["submitted"] = {"markdown": content, "notes": "Модель вернула текст без submit_review."}
            break
        for call in tool_calls:
            if isinstance(call, dict):
                name = call["function"]["name"]
                raw_args = call["function"].get("arguments") or "{}"
                call_id = call["id"]
            else:
                name = call.function.name
                raw_args = call.function.arguments or "{}"
                call_id = call.id
            log(f"инструмент {name}")
            result = _dispatch(name, raw_args, ctx)
            messages.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": json.dumps(result, ensure_ascii=False)[:12000],
            })
        if ctx["submitted"]:
            break

    if not ctx["submitted"] or not (ctx["submitted"].get("markdown") or "").strip():
        period = fmt_period(start, end)
        ctx["submitted"] = {
            "markdown": (
                f"# Обзор [{period}]\n\n"
                f"За период [{period}] высказываний, соответствующих правилам отбора, не обнаружено.\n"
            ),
            "notes": (ctx["submitted"] or {}).get("notes") or "Модель не вернула текст. Записана заготовка пустого периода.",
        }
    written = write_outputs(
        start,
        end,
        ctx["submitted"]["markdown"],
        ctx["submitted"].get("notes") or "",
        gathered["errors"],
        log,
    )
    written["candidates"] = len(candidates)
    written["reads"] = ctx["reads"]
    return written


def run_from_strings(start: str, end: str, **kwargs) -> dict:
    return run_review(parse_msk(start), parse_msk(end), **kwargs)
