"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

INT_FIELDS = ("release_year", "seasons", "episodes", "vote_count")
FLOAT_FIELDS = ("runtime_min", "binge_hours", "rating", "popularity")
BOOL_FIELDS = ("free_to_watch", "has_plot")


def _clean_str(value: Any) -> str | None:
    """Convert cell value to stripped string, or None if empty."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text if text else None


def _to_int(value: Any) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return int(float(value))


def _to_float(value: Any) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return float(value)


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return False


def load_sheet_dicts(workbook: openpyxl.Workbook, sheet_name: str) -> list[dict[str, Any]]:
    """Read a worksheet into a list of dicts, skipping trailing/blank rows."""
    ws = workbook[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    headers = [str(h).strip() for h in next(rows_iter)]
    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        records.append(dict(zip(headers, row)))
    return records


def clean_titles(raw_titles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize Titles rows according to the Data dictionary."""
    cleaned: list[dict[str, Any]] = []
    for row in raw_titles:
        item: dict[str, Any] = {}
        for key, val in row.items():
            if key in INT_FIELDS:
                item[key] = _to_int(val)
            elif key in FLOAT_FIELDS:
                item[key] = _to_float(val)
            elif key in BOOL_FIELDS:
                item[key] = _to_bool(val)
            else:
                item[key] = _clean_str(val)

        # Data dictionary rule: empty certification_in must be "Unknown", never safe/unsafe
        if not item.get("certification_in"):
            item["certification_in"] = "Unknown"

        cleaned.append(item)
    return cleaned


def clean_where_to_watch(raw_wtw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize Where to watch rows and restrict to India (IN)."""
    cleaned: list[dict[str, Any]] = []
    for row in raw_wtw:
        region = _clean_str(row.get("region"))
        if region != "IN":
            continue
        cleaned.append(
            {
                "title_id": _clean_str(row.get("title_id")),
                "title": _clean_str(row.get("title")),
                "platform": _clean_str(row.get("platform")),
                "platform_group": _clean_str(row.get("platform_group")),
                "access_type": _clean_str(row.get("access_type")),
                "region": region,
                "as_of": _clean_str(row.get("as_of")),
            }
        )
    return cleaned


def clean_simple_sheet(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip string values for reference sheets (Data dictionary, Sources and credits)."""
    return [{k: _clean_str(v) for k, v in row.items()} for row in raw_rows]


def join_watch_options(
    titles: list[dict[str, Any]], where_to_watch: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach deduplicated India watch options and platform_groups to each title."""
    grouped: dict[str, list[dict[str, str | None]]] = defaultdict(list)
    seen: dict[str, set[tuple[str | None, str | None, str | None]]] = defaultdict(set)

    for w in where_to_watch:
        tid = w.get("title_id")
        if not tid:
            continue
        sig = (w.get("platform_group"), w.get("access_type"), w.get("as_of"))
        if sig in seen[tid]:
            continue
        seen[tid].add(sig)
        grouped[tid].append(
            {
                "platform": w.get("platform"),
                "platform_group": w.get("platform_group"),
                "access_type": w.get("access_type"),
                "as_of": w.get("as_of"),
            }
        )

    enriched: list[dict[str, Any]] = []
    for t in titles:
        options = grouped.get(t["title_id"], [])
        platform_groups = sorted(
            {opt["platform_group"] for opt in options if opt.get("platform_group")}
        )
        enriched.append({**t, "watch_options": options, "platform_groups": platform_groups})
    return enriched


def run_phase1(xlsx_path: Path, output_dir: Path) -> dict[str, int]:
    """Load all 4 sheets from Excel, clean them, and save JSON outputs to output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        titles = clean_titles(load_sheet_dicts(wb, "Titles"))
        where_to_watch = clean_where_to_watch(load_sheet_dicts(wb, "Where to watch"))
        data_dictionary = clean_simple_sheet(load_sheet_dicts(wb, "Data dictionary"))
        sources_and_credits = clean_simple_sheet(load_sheet_dicts(wb, "Sources and credits"))
    finally:
        wb.close()

    titles_enriched = join_watch_options(titles, where_to_watch)

    outputs = {
        "titles_clean.json": titles,
        "where_to_watch_clean.json": where_to_watch,
        "data_dictionary.json": data_dictionary,
        "sources_and_credits.json": sources_and_credits,
        "titles_enriched.json": titles_enriched,
    }
    for filename, payload in outputs.items():
        (output_dir / filename).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    return {name: len(data) for name, data in outputs.items()}
