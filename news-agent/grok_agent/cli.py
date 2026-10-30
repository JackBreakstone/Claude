"""Запуск обзора из командной строки.

Пример:
  python3 news-agent/grok_agent/cli.py --from "2026-10-30 09:00" --to "2026-10-30 18:00"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grok_agent.agent import run_from_strings


def main() -> None:
    parser = argparse.ArgumentParser(description="Файл №1 за обзорный период (время по Москве)")
    parser.add_argument("--from", dest="start", required=True, help="Начало, МСК: 2026-10-30 09:00")
    parser.add_argument("--to", dest="end", required=True, help="Конец, МСК")
    parser.add_argument("--sources", default="", help="Номера источников, как в select_sources.py. Пусто — приоритет 1")
    parser.add_argument("--skip-x", action="store_true", help="Не читать X в этом запуске")
    args = parser.parse_args()
    result = run_from_strings(
        args.start,
        args.end,
        sources_spec=args.sources or None,
        include_x=not args.skip_x,
    )
    print(result["review"])
    print(result["errors"])


if __name__ == "__main__":
    main()
