"""Точка входу CLI для лабораторної роботи №5 (Варіант №5)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from labs.lab05.analysis import (
    DEFAULT_THRESHOLD,
    VARIANT_ID,
    AnalysisError,
    analyze_dataset,
)
from labs.lab05.parsing import ParseError, parse_page
from shared import student

INPUT_FILES = ("page_1.html", "page_2.html")


class PipelineError(Exception):
    """Контрольована помилка виконання пайплайна."""


def _resolve_variant_number() -> int:
    """Зчитує номер варіанта зі спільного модуля shared/student.py."""
    for attr in ("VARIANT_NUMBER", "variant_number", "VARIANT", "variant"):
        val = getattr(student, attr, None)
        if val is not None:
            return int(val)

    for container_name in ("STUDENT", "student", "STUDENT_INFO", "student_info"):
        container = getattr(student, container_name, None)
        if isinstance(container, dict):
            for key in ("VARIANT_NUMBER", "variant_number", "VARIANT", "variant"):
                if container.get(key) is not None:
                    return int(container[key])

    raise PipelineError(
        "У shared/student.py не знайдено номер варіанта VARIANT_NUMBER."
    )


def _read_html_file(file_path: Path) -> str:
    """Читає UTF-8 HTML-файл із зрозумілою діагностикою помилок."""
    if not file_path.exists() or not file_path.is_file():
        raise PipelineError(f"Відсутній вхідний файл: '{file_path}'.")
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise PipelineError(f"Помилка кодування UTF-8 у файлі '{file_path}'.") from exc
    except OSError as exc:
        raise PipelineError(f"Не вдалося прочитати файл '{file_path}': {exc}.") from exc


def _prepare_output_dir(output_dir: Path) -> None:
    """Перевіряє, що цільовий каталог порожній або створює його."""
    if output_dir.exists():
        if not output_dir.is_dir():
            raise PipelineError(f"Шлях результатів не є каталогом: '{output_dir}'.")
        if any(output_dir.iterdir()):
            raise PipelineError(
                f"Цільовий каталог '{output_dir}' непорожній. "
                "Вкажіть новий або порожній каталог без перезапису."
            )
    else:
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PipelineError(
                f"Не вдалося створити каталог результатів '{output_dir}': {exc}."
            ) from exc


def _write_outputs(
    output_dir: Path,
    clean_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    group_summary_df: pd.DataFrame,
    summary_payload: dict[str, Any],
) -> None:
    """Записує 4 вихідні файли звіту у кодуванні UTF-8."""
    clean_path = output_dir / "clean.csv"
    rejected_path = output_dir / "rejected.csv"
    group_path = output_dir / "group_summary.csv"
    summary_path = output_dir / "summary.json"

    try:
        clean_df.to_csv(clean_path, index=False, encoding="utf-8")
        rejected_df.to_csv(rejected_path, index=False, encoding="utf-8")
        group_summary_df.to_csv(group_path, index=False, encoding="utf-8")
        json_text = json.dumps(
            summary_payload, ensure_ascii=False, indent=2, allow_nan=False
        )
        summary_path.write_text(f"{json_text}\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise PipelineError(
            f"Помилка запису вихідних файлів у '{output_dir}': результат неповний ({exc})."
        ) from exc


def run_pipeline(input_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Виконує повний цикл: перевірка варіанта, парсинг, аналіз і запис."""
    variant = _resolve_variant_number()
    if variant != VARIANT_ID:
        raise PipelineError(
            f"Програму реалізовано для варіанта №{VARIANT_ID}, "
            f"але у shared/student.py вказано варіант №{variant}."
        )

    if not input_dir.exists() or not input_dir.is_dir():
        raise PipelineError(f"Каталог вхідних даних не існує: '{input_dir}'.")

    all_records: list[dict[str, str | int]] = []
    for filename in INPUT_FILES:
        file_path = input_dir / filename
        html_content = _read_html_file(file_path)
        try:
            page_records = parse_page(html_content, source_file=filename)
        except ParseError as exc:
            raise PipelineError(str(exc)) from exc
        all_records.extend(page_records)

    raw_df = pd.DataFrame(all_records)
    try:
        clean_df, rejected_df, group_summary_df, summary_payload = analyze_dataset(
            raw_df,
            variant=VARIANT_ID,
            threshold=DEFAULT_THRESHOLD,
        )
    except AnalysisError as exc:
        raise PipelineError(str(exc)) from exc

    _prepare_output_dir(output_dir)
    _write_outputs(output_dir, clean_df, rejected_df, group_summary_df, summary_payload)
    return summary_payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Розбір аргументів командного рядка."""
    parser = argparse.ArgumentParser(
        description="Аналіз HTML-даних ринку праці (Лабораторна робота №5, Варіант №5)."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Шлях до каталогу з файлами page_1.html та page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Шлях до нового або порожнього каталогу для збереження результатів",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Головна функція CLI."""
    args = parse_args(argv)
    try:
        summary = run_pipeline(input_dir=args.input_dir, output_dir=args.output_dir)
    except PipelineError as exc:
        print(f"Помилка: {exc}", file=sys.stderr)
        return 1

    q = summary["quality"]
    print(
        f"Аналіз успішно завершено. Файли збережено у '{args.output_dir}'. "
        f"Чистих записів: {q['clean_count']}, відхилено: {q['rejected_count']}, "
        f"дублікатів: {q['duplicate_count']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
