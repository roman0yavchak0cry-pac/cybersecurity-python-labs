"""Автоматизовані тести для лабораторної роботи №5 (Варіант №5)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from labs.lab05.analysis import analyze_dataset
from labs.lab05.main import main
from labs.lab05.parsing import ParseError, parse_page


def test_parse_html_ignores_outside_elements() -> None:
    """Картка в контейнері потрапляє до таблиці; елемент поза контейнером ігнорується."""
    html = """
    <html>
      <body>
        <aside><span class="y">999999</span>Поза контейнером</aside>
        <article class="measurement" data-id="OUT-01">
          <time datetime="2026-10-19">2026-10-19</time>
          <span class="group">group-1</span>
          <span class="x">10</span>
          <span class="y">20</span>
        </article>
        <main id="measurements">
          <article class="measurement featured" data-id="V05-001">
            <h2>Спостереження <span>1</span></h2>
            <time datetime="2026-10-19">Дата: 2026-10-19</time>
            <span class="group"> group-1 </span>
            <span class="x"> 0 </span>
            <span class="y"> 2,50 </span>
          </article>
        </main>
      </body>
    </html>
    """
    records = parse_page(html, source_file="page_1.html")
    assert len(records) == 1
    assert records[0] == {
        "source_file": "page_1.html",
        "card_index": 1,
        "record_id": "V05-001",
        "observed_at": "2026-10-19",
        "group": "group-1",
        "x": "0",
        "y": "2,50",
    }


def test_parse_html_missing_container_raises() -> None:
    """Відсутність main#measurements викликає ParseError."""
    with pytest.raises(ParseError):
        parse_page(
            "<html><body><div>Немає контейнера</div></body></html>", "page_1.html"
        )


def test_cleaning_comma_missing_and_invalid_y() -> None:
    """Десяткова кома перетворюється; пропуск y зберігається; текст у y відхиляється."""
    raw = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "V05-001",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "12,5",
                "y": "50,00",
            },
            {
                "source_file": "page_1.html",
                "card_index": 2,
                "record_id": "V05-002",
                "observed_at": "2026-10-19",
                "group": "group-2",
                "x": "20",
                "y": "—",
            },
            {
                "source_file": "page_1.html",
                "card_index": 3,
                "record_id": "V05-003",
                "observed_at": "2026-10-19",
                "group": "group-3",
                "x": "30",
                "y": "помилка",
            },
        ]
    )
    clean_df, rejected_df, _, summary = analyze_dataset(raw, variant=5, threshold=50)

    assert summary["quality"] == {
        "raw_count": 3,
        "rejected_count": 1,
        "duplicate_count": 0,
        "clean_count": 2,
        "missing_y_count": 1,
    }
    assert clean_df.loc[0, "x"] == pytest.approx(12.5)
    assert clean_df.loc[0, "y"] == pytest.approx(50.0)
    assert pd.isna(clean_df.loc[1, "y"])
    assert len(rejected_df) == 1
    assert rejected_df.loc[0, "record_id"] == "V05-003"
    assert rejected_df.loc[0, "reason"] != ""


def test_duplicate_id_keeps_first_valid_record() -> None:
    """Зберігається перший придатний запис; дублікат рахується окремо."""
    raw = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "V05-001",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "10",
                "y": "25,0",
            },
            {
                "source_file": "page_2.html",
                "card_index": 5,
                "record_id": "V05-001",
                "observed_at": "2026-10-20",
                "group": "group-2",
                "x": "99",
                "y": "99,0",
            },
        ]
    )
    clean_df, _, _, summary = analyze_dataset(raw, variant=5, threshold=50)

    assert summary["quality"]["duplicate_count"] == 1
    assert summary["quality"]["clean_count"] == 1
    assert clean_df.loc[0, "source_file"] == "page_1.html"
    assert clean_df.loc[0, "card_index"] == 1
    assert clean_df.loc[0, "y"] == pytest.approx(25.0)


def test_reference_example_section_6_2() -> None:
    """Контрольний приклад із розділу 6.2: X=[1,2,3], y=[10, None, 30], T=30."""
    raw = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "R-1",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "1",
                "y": "10",
            },
            {
                "source_file": "page_1.html",
                "card_index": 2,
                "record_id": "R-2",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "2",
                "y": "",
            },
            {
                "source_file": "page_1.html",
                "card_index": 3,
                "record_id": "R-3",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "3",
                "y": "30",
            },
        ]
    )
    _, _, group_df, summary = analyze_dataset(raw, variant=5, threshold=30)

    row = group_df.iloc[0]
    assert row["group"] == "group-1"
    assert row["rows"] == 3
    assert row["known_y"] == 2
    assert row["missing_y"] == 1
    assert row["mean_y"] == pytest.approx(20.0)
    assert row["median_y"] == pytest.approx(20.0)
    assert row["above_count"] == 1

    assert summary["numpy_summary"]["mean_y"] == pytest.approx(20.0)
    assert summary["numpy_summary"]["std_y"] == pytest.approx(10.0)
    assert summary["correlation"]["overall"] == {
        "pairs": 2,
        "r": None,
        "status": "insufficient_data",
    }
    assert summary["correlation"]["by_group"]["group-1"] == {
        "pairs": 2,
        "r": None,
        "status": "insufficient_data",
    }


def test_negative_linear_correlation_and_constant_input() -> None:
    """Парні спостереження x=[1,2,3], y=[3,2,1] дають r ≈ -1; сталий x дає constant_input."""
    raw = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "N-1",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "1",
                "y": "3",
            },
            {
                "source_file": "page_1.html",
                "card_index": 2,
                "record_id": "N-2",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "2",
                "y": "2",
            },
            {
                "source_file": "page_1.html",
                "card_index": 3,
                "record_id": "N-3",
                "observed_at": "2026-10-19",
                "group": "group-1",
                "x": "3",
                "y": "1",
            },
            {
                "source_file": "page_1.html",
                "card_index": 4,
                "record_id": "C-1",
                "observed_at": "2026-10-19",
                "group": "group-4",
                "x": "100",
                "y": "10",
            },
            {
                "source_file": "page_1.html",
                "card_index": 5,
                "record_id": "C-2",
                "observed_at": "2026-10-19",
                "group": "group-4",
                "x": "100",
                "y": "20",
            },
            {
                "source_file": "page_1.html",
                "card_index": 6,
                "record_id": "C-3",
                "observed_at": "2026-10-19",
                "group": "group-4",
                "x": "100",
                "y": "30",
            },
        ]
    )
    _, _, _, summary = analyze_dataset(raw, variant=5, threshold=50)

    g1 = summary["correlation"]["by_group"]["group-1"]
    assert g1["status"] == "ok"
    assert g1["pairs"] == 3
    assert g1["r"] == pytest.approx(-1.0)

    g4 = summary["correlation"]["by_group"]["group-4"]
    assert g4 == {"pairs": 3, "r": None, "status": "constant_input"}


def test_cli_variant_05_full_run_and_non_empty_guard(tmp_path: Path, capsys) -> None:
    """Перевірка повного запуску на даних варіанта 5 та відмови перезапису непорожнього каталогу."""
    data_dir = Path(__file__).resolve().parents[1] / "data" / "variant_05"
    if not data_dir.exists():
        pytest.skip("Локальні файли variant_05 відсутні")

    out_dir = tmp_path / "run_01"
    exit_code = main(["--input-dir", str(data_dir), "--output-dir", str(out_dir)])
    assert exit_code == 0

    for fname in ("clean.csv", "rejected.csv", "group_summary.csv", "summary.json"):
        assert (out_dir / fname).is_file()

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 5
    assert summary["threshold"] == 50
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["correlation"]["by_group"]["group-4"]["status"] == "constant_input"

    second_code = main(["--input-dir", str(data_dir), "--output-dir", str(out_dir)])
    captured = capsys.readouterr()
    assert second_code == 1
    assert "непорожній" in captured.err
