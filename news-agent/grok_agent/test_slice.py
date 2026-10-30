"""Проверки без сети и без ключа."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grok_agent import agent
from grok_agent.collect import compress_nums, file_stamp, fmt_period, parse_msk
from grok_agent.prompt import SYSTEM_PROMPT


class Msg:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls

    def model_dump(self, exclude_none=True):
        data = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            data["tool_calls"] = self.tool_calls
        return data


class SliceTest(unittest.TestCase):
    def test_prompt_is_rules_not_claude(self):
        self.assertIn("a1", SYSTEM_PROMPT.lower() + "файл №1")
        self.assertIn("submit_review", SYSTEM_PROMPT)
        self.assertNotIn("Claude ведёт", SYSTEM_PROMPT)
        self.assertNotIn("anthropic", SYSTEM_PROMPT.lower())

    def test_ranges(self):
        self.assertEqual(compress_nums([1, 2, 3, 5, 8, 9]), "1-3,5,8-9")

    def test_moscow_period(self):
        start = parse_msk("2026-10-30T09:00")
        end = parse_msk("2026-10-30 12:30")
        self.assertEqual(start.utcoffset(), timedelta(hours=3))
        self.assertEqual(fmt_period(start, end), "09:00; 30.10.2026 - 12:30; 30.10.2026")
        self.assertTrue(file_stamp(end).startswith("обзор_12.30_30.10.2026"))

    def test_tool_loop_writes_file(self):
        calls = {"n": 0}

        def fake_collect(start, end, work, sources_spec=None, include_x=True, log=print):
            return {
                "candidates": [{
                    "source_name": "Тест",
                    "priority": 1,
                    "kind": "tg",
                    "title": "заявление",
                    "url": "https://example.test/1",
                    "time": "2026-10-30T10:00:00+00:00",
                    "keyword": True,
                    "text": "Мы продолжаем поддерживать Украину.",
                }],
                "errors": ["Telegram demo: не прочитан"],
            }

        def complete(messages, tools):
            calls["n"] += 1
            if calls["n"] == 1:
                return Msg(tool_calls=[{
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "get_candidates", "arguments": "{}"},
                }])
            payload = {
                "markdown": "# Обзор [09:00; 30.10.2026 - 12:00; 30.10.2026]\n\n## Главное за период\n\nТест.",
                "notes": "сомнений нет",
            }
            return Msg(tool_calls=[{
                "id": "c2",
                "type": "function",
                "function": {"name": "submit_review", "arguments": json.dumps(payload, ensure_ascii=False)},
            }])

        with tempfile.TemporaryDirectory() as tmp:
            agent.RUNS = Path(tmp)
            original = agent.collect
            agent.collect = fake_collect
            try:
                result = agent.run_review(
                    parse_msk("2026-10-30 09:00"),
                    parse_msk("2026-10-30 12:00"),
                    include_x=False,
                    log=lambda *_: None,
                    complete=complete,
                )
            finally:
                agent.collect = original
            text = Path(result["review"]).read_text(encoding="utf-8")
            errors = Path(result["errors"]).read_text(encoding="utf-8")
        self.assertIn("Главное за период", text)
        self.assertIn("Telegram demo", errors)
        self.assertEqual(calls["n"], 2)
        self.assertGreaterEqual(result["candidates"], 1)


if __name__ == "__main__":
    unittest.main()
