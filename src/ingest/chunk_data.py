"""Phase 2: Build 1-title-per-chunk documents and flat ChromaDB metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _str_or_empty(value: Any) -> str:
    return "" if value is None else str(value)


def _int_or_sentinel(value: Any, sentinel: int = -1) -> int:
    return sentinel if value is None else int(value)


def _float_or_sentinel(value: Any, sentinel: float = -1.0) -> float:
    return sentinel if value is None else float(value)


def build_chunk(record: dict[str, Any]) -> dict[str, Any]:
    """Convert an enriched title record into a ChromaDB-ready chunk."""
    platform_groups = record.get("platform_groups") or []
    platform_groups_pipe = f"|{'|'.join(platform_groups)}|" if platform_groups else ""
    watch_options = record.get("watch_options") or []

    metadata: dict[str, str | int | float | bool] = {
        "title_id": _str_or_empty(record.get("title_id")),
        "type": _str_or_empty(record.get("type")),
        "title": _str_or_empty(record.get("title")),
        "original_title": _str_or_empty(record.get("original_title")),
        "language": _str_or_empty(record.get("language")),
        "industry": _str_or_empty(record.get("industry")),
        "origin_country": _str_or_empty(record.get("origin_country")),
        "release_year": _int_or_sentinel(record.get("release_year")),
        "era": _str_or_empty(record.get("era")),
        "runtime_min": _float_or_sentinel(record.get("runtime_min")),
        "length_bucket": _str_or_empty(record.get("length_bucket")),
        "seasons": _int_or_sentinel(record.get("seasons")),
        "episodes": _int_or_sentinel(record.get("episodes")),
        "binge_hours": _float_or_sentinel(record.get("binge_hours")),
        "status": _str_or_empty(record.get("status")),
        "certification_in": _str_or_empty(record.get("certification_in") or "Unknown"),
        "genres": _str_or_empty(record.get("genres")),
        "keywords": _str_or_empty(record.get("keywords")),
        "mood": _str_or_empty(record.get("mood")),
        "themes": _str_or_empty(record.get("themes")),
        "intensity": _str_or_empty(record.get("intensity")),
        "watch_with": _str_or_empty(record.get("watch_with")),
        "content_notes": _str_or_empty(record.get("content_notes")),
        "hook": _str_or_empty(record.get("hook")),
        "overview": _str_or_empty(record.get("overview")),
        "director_or_creator": _str_or_empty(record.get("director_or_creator")),
        "top_cast": _str_or_empty(record.get("top_cast")),
        "rating": _float_or_sentinel(record.get("rating"), 0.0),
        "vote_count": _int_or_sentinel(record.get("vote_count"), 0),
        "popularity": _float_or_sentinel(record.get("popularity"), 0.0),
        "streaming_in": _str_or_empty(record.get("streaming_in")),
        "free_to_watch": bool(record.get("free_to_watch", False)),
        "platform_groups": platform_groups_pipe,
        "watch_options_json": json.dumps(watch_options, ensure_ascii=False),
        "watch_page_url": _str_or_empty(record.get("watch_page_url")),
        "poster_url": _str_or_empty(record.get("poster_url")),
        "tmdb_url": _str_or_empty(record.get("tmdb_url")),
        "imdb_url": _str_or_empty(record.get("imdb_url")),
        "has_plot": bool(record.get("has_plot", False)),
        "data_as_of": _str_or_empty(record.get("data_as_of")),
    }

    return {
        "id": _str_or_empty(record.get("title_id")),
        "document": _str_or_empty(record.get("search_text")),
        "metadata": metadata,
    }


def run_phase2(enriched_path: Path, output_path: Path) -> int:
    """Read titles_enriched.json, build 3,000 chunks, and save to chunks.json."""
    records = json.loads(enriched_path.read_text(encoding="utf-8"))
    chunks = [build_chunk(rec) for rec in records]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(chunks, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return len(chunks)
