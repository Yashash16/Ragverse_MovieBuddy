"""Phase 4: Deterministic filter parsing + FastEmbed/ChromaDB hybrid retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re
from typing import Any

from src.ingest.embed_and_index import get_chroma_collection, get_embedding_model

LANGUAGES = [
    "Kannada", "Hindi", "Tamil", "Telugu", "Malayalam",
    "English", "Korean", "Japanese", "Spanish", "French",
]

INDUSTRY_ALIASES = {
    "sandalwood": "Sandalwood",
    "bollywood": "Bollywood",
    "kollywood": "Kollywood",
    "tollywood": "Tollywood",
    "mollywood": "Mollywood",
    "hollywood": "Hollywood and English",
}

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "amazon prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "jiocinema": "JioCinema",
    "mx player": "MX Player",
    "sun nxt": "Sun NXT",
    "youtube": "YouTube",
    "aha": "aha",
}

AVOID_NOTE_ALIASES = {
    "violence": "Violence",
    "gore": "Gore",
    "drugs": "Drugs",
    "sexual content": "Sexual content",
    "nudity": "Sexual content",
    "strong language": "Strong language",
    "profanity": "Strong language",
}


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_text: str
    content_type: str | None = None
    languages: list[str] = field(default_factory=list)
    industry: str | None = None
    era: str | None = None
    max_runtime_min: float | None = None
    free_only: bool = False
    certification_u_only: bool = False
    platforms: list[str] = field(default_factory=list)
    intensity: str | None = None
    watch_with: str | None = None
    avoid_notes: list[str] = field(default_factory=list)
    more_like_title: str | None = None


def parse_query_filters(query: str) -> ParsedQuery:
    """Extract structured metadata filters and vibe text from a natural language query."""
    q_low = query.lower().strip()
    parsed = ParsedQuery(raw_query=query, vibe_text=query.strip())

    # Type: Movie vs Series
    if re.search(r"\b(series|tv show|tv series|web series|shows)\b", q_low):
        parsed.content_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", q_low):
        parsed.content_type = "Movie"

    # Languages
    for lang in LANGUAGES:
        if re.search(rf"\b{re.escape(lang.lower())}\b", q_low):
            parsed.languages.append(lang)

    # Industry
    for alias, canonical in INDUSTRY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_low):
            parsed.industry = canonical
            break

    # Era (e.g., 1990s, 90s, 2010s)
    era_match = re.search(r"\b(19\d0|20\d0)s\b", q_low)
    if era_match:
        parsed.era = f"{era_match.group(1)}s"
    else:
        short_era = re.search(r"\b([789]0)s\b", q_low)
        if short_era:
            parsed.era = f"19{short_era.group(1)}s"

    # Free to watch (avoid matching 'spoiler-free' or 'violence-free')
    if re.search(r"\bfree to watch\b|\bfor free\b|\bfree\b(?!-)", q_low) and not re.search(
        r"(spoiler|violence|gore|ad)[-\s]+free", q_low
    ):
        parsed.free_only = True

    # Runtime (e.g., "under 2 hours", "under 90 mins", "less than 1.5 hrs")
    hr_match = re.search(r"(?:under|less than|within|max)\s+(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)", q_low)
    min_match = re.search(r"(?:under|less than|within|max)\s+(\d+)\s*(?:minutes?|mins?)", q_low)
    if hr_match:
        parsed.max_runtime_min = float(hr_match.group(1)) * 60.0
    elif min_match:
        parsed.max_runtime_min = float(min_match.group(1))

    # Kids / U-rated safety
    if re.search(r"\b(u[- ]rated|u certificate|for kids|kids safe)\b", q_low):
        parsed.certification_u_only = True

    # Platforms
    for alias, canonical in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_low) and canonical not in parsed.platforms:
            parsed.platforms.append(canonical)

    # Intensity
    if re.search(r"\b(light|feel[- ]good|chill|easy)\b", q_low):
        parsed.intensity = "Light"
    elif re.search(r"\b(heavy|dark|intense|gritty)\b", q_low):
        parsed.intensity = "Heavy"

    # Watch with
    if re.search(r"\b(family)\b", q_low):
        parsed.watch_with = "Family"
    elif re.search(r"\b(friends)\b", q_low):
        parsed.watch_with = "Friends"
    elif re.search(r"\b(date|date night)\b", q_low):
        parsed.watch_with = "Date"
    elif re.search(r"\b(alone|solo)\b", q_low):
        parsed.watch_with = "Alone"

    # Content to avoid
    for alias, canonical in AVOID_NOTE_ALIASES.items():
        if re.search(rf"\b(?:no|avoid|without)\s+{re.escape(alias)}\b", q_low):
            if canonical not in parsed.avoid_notes:
                parsed.avoid_notes.append(canonical)

    # More like <title>
    ml_match = re.search(r"(?:more like|similar to)\s+[\"']?([^\"',.?]+)", query, re.IGNORECASE)
    if ml_match:
        parsed.more_like_title = ml_match.group(1).strip()

    return parsed


def _build_chroma_where(parsed: ParsedQuery) -> dict[str, Any] | None:
    """Build a ChromaDB `where` clause from scalar/numeric/boolean filters."""
    clauses: list[dict[str, Any]] = []
    if parsed.content_type:
        clauses.append({"type": parsed.content_type})
    if len(parsed.languages) == 1:
        clauses.append({"language": parsed.languages[0]})
    elif len(parsed.languages) > 1:
        clauses.append({"language": {"$in": parsed.languages}})
    if parsed.industry:
        clauses.append({"industry": parsed.industry})
    if parsed.era:
        clauses.append({"era": parsed.era})
    if parsed.free_only:
        clauses.append({"free_to_watch": True})
    if parsed.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$gt": 0.0}})
        clauses.append({"runtime_min": {"$lte": parsed.max_runtime_min}})
    if parsed.certification_u_only:
        clauses.append({"certification_in": "U"})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(meta: dict[str, Any], parsed: ParsedQuery) -> bool:
    """Apply post-query checks on multi-value string fields."""
    if parsed.platforms:
        pg = meta.get("platform_groups", "")
        if not any(f"|{p}|" in pg for p in parsed.platforms):
            return False
    if parsed.intensity and meta.get("intensity", "") != parsed.intensity:
        return False
    if parsed.watch_with and parsed.watch_with not in meta.get("watch_with", ""):
        return False
    if parsed.avoid_notes:
        notes = meta.get("content_notes", "")
        if any(n in notes for n in parsed.avoid_notes):
            return False
    if parsed.certification_u_only and meta.get("certification_in") != "U":
        return False
    return True


def _hybrid_score(distance: float, meta: dict[str, Any]) -> float:
    """Blend cosine similarity (75%) with audience rating & vote count (25%)."""
    similarity = max(0.0, 1.0 - distance)
    rating_norm = min(1.0, max(0.0, float(meta.get("rating", 0.0)) / 10.0))
    votes = max(0, int(meta.get("vote_count", 0)))
    vote_norm = min(1.0, math.log10(votes + 1) / 4.5)
    quality = 0.7 * rating_norm + 0.3 * vote_norm
    return round(0.75 * similarity + 0.25 * quality, 4)


def _find_seed_title(collection: Any, title_query: str) -> tuple[str, str] | None:
    """Find a seed title_id and document for 'more like <title>' queries."""
    target = title_query.lower().strip()
    all_rows = collection.get(include=["documents", "metadatas"])
    best: tuple[str, str] | None = None
    for tid, doc, meta in zip(all_rows["ids"], all_rows["documents"], all_rows["metadatas"]):
        t = (meta.get("title") or "").lower().strip()
        if t == target:
            return tid, doc
        if target in t and best is None:
            best = (tid, doc)
    return best


class MovieBuddyRetriever:
    """Local CPU retriever backed by FastEmbed and persistent ChromaDB."""

    def __init__(self, chroma_dir: Path) -> None:
        self.model = get_embedding_model()
        self.collection = get_chroma_collection(chroma_dir)

    def _run_search(
        self,
        query_vec: list[float],
        parsed: ParsedQuery,
        exclude_id: str | None = None,
        n_fetch: int = 60,
    ) -> list[dict[str, Any]]:
        where = _build_chroma_where(parsed)
        total = self.collection.count()
        res = self.collection.query(
            query_embeddings=[query_vec],
            n_results=min(n_fetch, total),
            where=where,
        )
        candidates: list[dict[str, Any]] = []
        for tid, dist, meta in zip(res["ids"][0], res["distances"][0], res["metadatas"][0]):
            if exclude_id and tid == exclude_id:
                continue
            if not _passes_post_filters(meta, parsed):
                continue
            sim = round(max(0.0, 1.0 - dist), 4)
            score = _hybrid_score(dist, meta)
            candidates.append(
                {
                    "title_id": tid,
                    "similarity": sim,
                    "score": score,
                    "metadata": meta,
                }
            )
        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:5]

    def _suggest_relaxations(
        self, query_vec: list[float], parsed: ParsedQuery, exclude_id: str | None
    ) -> list[str]:
        """Probe single-filter relaxations to tell the user what to loosen."""
        suggestions: list[str] = []
        probes: list[tuple[str, dict[str, Any]]] = []
        if parsed.free_only:
            probes.append(("free to watch", {"free_only": False}))
        if parsed.max_runtime_min is not None:
            probes.append((f"under {int(parsed.max_runtime_min)} mins", {"max_runtime_min": None}))
        if parsed.platforms:
            probes.append((f"platform ({', '.join(parsed.platforms)})", {"platforms": []}))
        if parsed.era:
            probes.append((f"era ({parsed.era})", {"era": None}))
        if parsed.intensity:
            probes.append((f"intensity ({parsed.intensity})", {"intensity": None}))
        if parsed.watch_with:
            probes.append((f"watch with ({parsed.watch_with})", {"watch_with": None}))
        if parsed.languages:
            probes.append((f"language ({', '.join(parsed.languages)})", {"languages": []}))

        for label, overrides in probes:
            relaxed = ParsedQuery(**{**parsed.__dict__, **overrides})
            hits = self._run_search(query_vec, relaxed, exclude_id=exclude_id)
            if hits:
                suggestions.append(f"Relax '{label}' ({len(hits)} match(es) found)")
        return suggestions

    def retrieve(self, query: str) -> dict[str, Any]:
        """Execute hybrid retrieval and return up to 5 picks or relaxation advice."""
        parsed = parse_query_filters(query)
        exclude_id: str | None = None
        vibe_text = parsed.vibe_text

        if parsed.more_like_title:
            seed = _find_seed_title(self.collection, parsed.more_like_title)
            if seed is None:
                return {
                    "query": query,
                    "parsed_filters": parsed,
                    "results": [],
                    "message": f"'{parsed.more_like_title}' is not in the 3,000-title dataset.",
                    "relaxation_suggestions": ["Describe the mood, genre, or plot vibe instead."],
                }
            exclude_id, vibe_text = seed

        query_vec = next(self.model.embed([vibe_text])).tolist()
        results = self._run_search(query_vec, parsed, exclude_id=exclude_id)

        if not results:
            suggestions = self._suggest_relaxations(query_vec, parsed, exclude_id=exclude_id)
            return {
                "query": query,
                "parsed_filters": parsed,
                "results": [],
                "message": "Nothing in the 3,000-title dataset matches all of those filters.",
                "relaxation_suggestions": suggestions
                or ["Try broadening your language, platform, or runtime filters."],
            }

        return {
            "query": query,
            "parsed_filters": parsed,
            "results": results,
            "message": f"Found {len(results)} matching pick(s).",
            "relaxation_suggestions": [],
        }
