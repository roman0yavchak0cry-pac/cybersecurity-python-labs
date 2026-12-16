"""Очищення даних, групові зведення та статистичний аналіз (Варіант №5)."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

VARIANT_ID = 5
DOMAIN = "Ринок праці: вакансія"
X_LABEL = "Потрібний досвід, міс"
Y_LABEL = "Пропонована зарплата, тис. грн"
DEFAULT_THRESHOLD = 50.0

ALLOWED_GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y_TOKENS = frozenset({"", "—", "-", "–"})
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
REJECTED_COLUMNS = [*RAW_COLUMNS, "reason"]
GROUP_SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


class AnalysisError(ValueError):
    """Помилка під час перевірки або статистичного обчислення даних."""


def _is_valid_iso_date(value: str) -> bool:
    """Перевіряє точний формат YYYY-MM-DD та реальність календарної дати."""
    if not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _parse_non_negative_float(raw_text: str) -> float | None:
    """Перетворює рядок на скінченне невід'ємне число або повертає None."""
    normalized = raw_text.strip().replace(",", ".")
    if not normalized:
        return None
    try:
        value = float(normalized)
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0.0:
        return None
    return value


def _validate_row(row: pd.Series) -> tuple[bool, str, float | None, float | None]:
    """Перевіряє один первинний рядок за правилами розділу 3.3."""
    record_id = str(row["record_id"]).strip()
    if not record_id:
        return False, "Порожній обов'язковий ідентифікатор record_id", None, None

    observed_at = str(row["observed_at"]).strip()
    if not _is_valid_iso_date(observed_at):
        return (
            False,
            f"Некоректна календарна дата observed_at: '{observed_at}'",
            None,
            None,
        )

    group = str(row["group"]).strip()
    if group not in ALLOWED_GROUPS:
        return False, f"Невідоме значення групи: '{group}'", None, None

    x_raw = str(row["x"]).strip()
    x_num = _parse_non_negative_float(x_raw)
    if x_num is None:
        return False, f"Некоректне або від'ємне значення x: '{x_raw}'", None, None

    y_raw = str(row["y"]).strip()
    if y_raw in MISSING_Y_TOKENS:
        return True, "", x_num, None

    y_num = _parse_non_negative_float(y_raw)
    if y_num is None:
        return False, f"Некоректне або від'ємне значення y: '{y_raw}'", None, None

    return True, "", x_num, y_num


def clean_records(
    raw_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Очищує первинну таблицю, відокремлює відхилення та прибирає дублікати."""
    if raw_df.empty:
        raise AnalysisError("Первинна таблиця записів порожня.")

    raw_count = len(raw_df)
    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for _, row in raw_df.iterrows():
        is_valid, reason, x_val, y_val = _validate_row(row)
        if not is_valid:
            rejected_entry = {col: row[col] for col in RAW_COLUMNS}
            rejected_entry["reason"] = reason
            rejected_rows.append(rejected_entry)
            continue

        valid_rows.append(
            {
                "source_file": str(row["source_file"]),
                "card_index": int(row["card_index"]),
                "record_id": str(row["record_id"]).strip(),
                "observed_at": str(row["observed_at"]).strip(),
                "group": str(row["group"]).strip(),
                "x": x_val,
                "y": np.nan if y_val is None else y_val,
            }
        )

    rejected_df = pd.DataFrame(rejected_rows, columns=REJECTED_COLUMNS)
    rejected_count = len(rejected_df)

    if not valid_rows:
        raise AnalysisError("Після очищення не залишилося жодного придатного рядка.")

    valid_df = pd.DataFrame(valid_rows, columns=RAW_COLUMNS)
    valid_df["x"] = pd.to_numeric(valid_df["x"], errors="raise").astype(float)
    valid_df["y"] = pd.to_numeric(valid_df["y"], errors="raise").astype(float)

    before_dedup = len(valid_df)
    clean_df = valid_df.drop_duplicates(subset=["record_id"], keep="first").reset_index(
        drop=True
    )
    clean_count = len(clean_df)
    duplicate_count = before_dedup - clean_count
    missing_y_count = int(clean_df["y"].isna().sum())

    if raw_count != rejected_count + duplicate_count + clean_count:
        raise AnalysisError("Порушено баланс кількості рядків після очищення.")

    quality = {
        "raw_count": raw_count,
        "rejected_count": rejected_count,
        "duplicate_count": duplicate_count,
        "clean_count": clean_count,
        "missing_y_count": missing_y_count,
    }
    return clean_df, rejected_df, quality


def build_group_summary(clean_df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Формує групове зведення за ознакою group."""
    summary_rows: list[dict[str, Any]] = []

    for group_name, group_df in clean_df.groupby("group", sort=True):
        rows = len(group_df)
        known_series = group_df["y"].dropna()
        known_y = len(known_series)
        missing_y = rows - known_y

        if known_y == 0:
            mean_y: float | None = None
            median_y: float | None = None
            above_count = 0
        else:
            mean_y = float(known_series.mean())
            median_y = float(known_series.median())
            above_count = int((known_series >= threshold).sum())

        summary_rows.append(
            {
                "group": str(group_name),
                "rows": rows,
                "known_y": known_y,
                "missing_y": missing_y,
                "mean_y": mean_y,
                "median_y": median_y,
                "above_count": above_count,
            }
        )

    return pd.DataFrame(summary_rows, columns=GROUP_SUMMARY_COLUMNS).sort_values(
        by="group", ascending=True
    )


def compute_numpy_summary(clean_df: pd.DataFrame) -> dict[str, float | None]:
    """Обчислює середнє та стандартне відхилення (ddof=0) для всіх відомих y."""
    known_values = clean_df["y"].dropna().to_numpy(dtype=float)
    if known_values.size == 0:
        return {"mean_y": None, "std_y": None}

    if not np.all(np.isfinite(known_values)):
        raise AnalysisError("Масив відомих значень y містить нескінченні числа.")

    mean_val = float(np.mean(known_values))
    std_val = float(np.std(known_values, ddof=0))

    if not (math.isfinite(mean_val) and math.isfinite(std_val)):
        raise AnalysisError(
            "Некоректний результат обчислення NumPy (NaN або нескінченність)."
        )

    return {"mean_y": mean_val, "std_y": std_val}


def _pearson_for_subset(df: pd.DataFrame) -> dict[str, int | float | str | None]:
    """Обчислює коефіцієнт кореляції Пірсона для повних пар (x, y)."""
    valid_mask = df["x"].notna() & df["y"].notna()
    paired = df.loc[valid_mask, ["x", "y"]]
    pairs_count = len(paired)

    if pairs_count < 3:
        return {"pairs": pairs_count, "r": None, "status": "insufficient_data"}

    x_arr = paired["x"].to_numpy(dtype=float)
    y_arr = paired["y"].to_numpy(dtype=float)

    if np.ptp(x_arr) == 0.0 or np.ptp(y_arr) == 0.0:
        return {"pairs": pairs_count, "r": None, "status": "constant_input"}

    result = pearsonr(x_arr, y_arr)
    r_value = float(result.statistic)
    if not math.isfinite(r_value):
        raise AnalysisError(
            "Бібліотека SciPy повернула нескінченний або NaN коефіцієнт кореляції."
        )

    return {"pairs": pairs_count, "r": r_value, "status": "ok"}


def analyze_dataset(
    raw_df: pd.DataFrame,
    variant: int = VARIANT_ID,
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Повний конвеєр аналізу: очищення, зведення, NumPy та кореляція."""
    clean_df, rejected_df, quality = clean_records(raw_df)
    group_summary_df = build_group_summary(clean_df, threshold=threshold)
    numpy_summary = compute_numpy_summary(clean_df)

    overall_corr = _pearson_for_subset(clean_df)
    by_group_corr: dict[str, dict[str, int | float | str | None]] = {}
    for group_name, group_df in clean_df.groupby("group", sort=True):
        by_group_corr[str(group_name)] = _pearson_for_subset(group_df)

    threshold_out: int | float = (
        int(threshold) if float(threshold).is_integer() else float(threshold)
    )

    summary_payload: dict[str, Any] = {
        "variant": int(variant),
        "threshold": threshold_out,
        "quality": quality,
        "numpy_summary": numpy_summary,
        "correlation": {
            "overall": overall_corr,
            "by_group": by_group_corr,
        },
    }
    return clean_df, rejected_df, group_summary_df, summary_payload
