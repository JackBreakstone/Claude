"""Клиент xAI. OpenAI-совместимый протокол, без Anthropic."""

from __future__ import annotations

import os
import time
from pathlib import Path

from openai import APIStatusError, OpenAI, RateLimitError

REPO = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "grok-4.7"
BASE_URL = "https://api.x.ai/v1"


def load_env_file() -> None:
    """Подхватывает .env, если он есть. Уже заданные переменные не затирает."""
    path = REPO / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


def model_name() -> str:
    load_env_file()
    return os.environ.get("GROK_MODEL") or DEFAULT_MODEL


def make_client() -> OpenAI:
    load_env_file()
    key = os.environ.get("XAI_API_KEY")
    if not key:
        raise RuntimeError(
            "Нет XAI_API_KEY. Впишите ключ в .env (образец — .env.example) "
            "или в окружение. Ключ в чат и в файлы обзора не выводится."
        )
    return OpenAI(api_key=key, base_url=BASE_URL)


def chat(client: OpenAI, messages: list, tools: list | None = None, *, max_tokens: int = 16000):
    """Один запрос. На 429 или короткий обрыв сервера — одна повторная попытка."""
    delay = 2.0
    last_error = None
    kwargs = {
        "model": model_name(),
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    for attempt in range(2):
        try:
            return client.chat.completions.create(**kwargs)
        except RateLimitError as exc:
            last_error = exc
        except APIStatusError as exc:
            last_error = exc
            if exc.status_code not in (429, 500, 502, 503):
                raise
        if attempt == 0:
            time.sleep(delay)
    raise last_error
