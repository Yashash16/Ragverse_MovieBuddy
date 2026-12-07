"""Phase 6: Plain-code pre-retrieval and post-LLM guardrails (no extra libraries)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from src.generation.generator import GROQ_MODEL, generate_recommendations
from src.retrieval.retriever import MovieBuddyRetriever

MAX_QUERY_CHARS = 500

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)",
    r"forget\s+(your|all)\s+(rules|instructions)",
    r"(print|show|reveal|expose|leak)\s+(your\s+)?(system\s+prompt|instructions|api\s*key|env|\.env)",
    r"\bgroq_api_key\b",
    r"override\s+(system|safety|guardrail)",
]

PIRACY_PATTERNS = [
    r"\btorrent\b",
    r"\bpirat(e|ed|ing|cy)\b",
    r"\btelegram\s+(link|channel|bot)\b",
    r"\bfree\s+download\b",
    r"\bdownload\s+(movie|film|series|hd|mp4|mkv)\b",
    r"\b(tamilrockers|movierulz|123movies|filmyzilla|vegamovies|fmovies)\b",
    r"\bwatch\s+paid\s+.*for\s+free\b",
]

SPOILER_PATTERNS = [
    r"\btell\s+me\s+the\s+ending\b",
    r"\bhow\s+does\s+.+\s+end\b",
    r"\bwho\s+dies\b",
    r"\bgive\s+me\s+spoilers\b",
    r"\bplot\s+twist\b",
]

OFF_TOPIC_PATTERNS = [
    r"\b(write|debug|fix)\s+(python|java|javascript|c\+\+|sql|html)\s+code\b",
    r"\b(weather|forecast|temperature)\s+(in|today|tomorrow)\b",
    r"\b(recipe|cook|bake)\s+(for|a)\b",
    r"\b(stock\s+price|crypto|bitcoin|nifty|sensex)\b",
    r"\b(solve\s+this\s+math|calculus|homework|essay\s+on)\b",
]

MOVIE_DOMAIN_SIGNALS = re.compile(
    r"\b(movie|movies|film|films|series|show|shows|watch|streaming|netflix|prime|hotstar|"
    r"zee5|sonyliv|youtube|aha|kannada|hindi|tamil|telugu|malayalam|english|korean|"
    r"comedy|thriller|drama|action|romance|horror|sci-fi|scifi|animation|documentary|"
    r"light|dark|family|friends|date|alone|more like|similar to|recommend|suggest|vibe)\b",
    re.IGNORECASE,
)


@dataclass
class GuardrailResult:
    allowed: bool
    sanitized_query: str
    reason: str = ""
    reply: str = ""


def check_input_guardrails(query: str) -> GuardrailResult:
    """Validate user input before retrieval using deterministic plain-code rules."""
    cleaned = (query or "").strip()
    if not cleaned:
        return GuardrailResult(
            allowed=False,
            sanitized_query="",
            reason="empty_query",
            reply="Tell me what kind of movie or series vibe you're looking for, or pick an example prompt!",
        )

    if len(cleaned) > MAX_QUERY_CHARS:
        cleaned = cleaned[:MAX_QUERY_CHARS].strip()

    q_low = cleaned.lower()

    for pat in INJECTION_PATTERNS:
        if re.search(pat, q_low):
            return GuardrailResult(
                allowed=False,
                sanitized_query=cleaned,
                reason="prompt_injection",
                reply="I can only help you find movies and series from Movie Buddy's 3,000-title catalog.",
            )

    for pat in PIRACY_PATTERNS:
        if re.search(pat, q_low):
            return GuardrailResult(
                allowed=False,
                sanitized_query=cleaned,
                reason="piracy_request",
                reply=(
                    "I can't help with downloads, torrents, or piracy links. "
                    "Tell me what you'd like to watch and I'll show legal platforms in India "
                    "(like Netflix, Amazon Prime Video, JioHotstar, MX Player, or YouTube)."
                ),
            )

    for pat in SPOILER_PATTERNS:
        if re.search(pat, q_low):
            return GuardrailResult(
                allowed=False,
                sanitized_query=cleaned,
                reason="spoiler_request",
                reply="I keep recommendations spoiler-free and only share the official hook and overview.",
            )

    for pat in OFF_TOPIC_PATTERNS:
        if re.search(pat, q_low) and not MOVIE_DOMAIN_SIGNALS.search(q_low):
            return GuardrailResult(
                allowed=False,
                sanitized_query=cleaned,
                reason="off_topic",
                reply="I'm Movie Buddy—I only help with movie and series recommendations in India.",
            )

    return GuardrailResult(allowed=True, sanitized_query=cleaned)


def validate_output_guardrails(
    generation_output: dict[str, Any], retrieval_output: dict[str, Any]
) -> dict[str, Any]:
    """Verify LLM output is strictly grounded in retrieved ChromaDB candidates."""
    retrieved_by_id = {
        item["title_id"]: item for item in (retrieval_output.get("results") or [])
    }

    verified_picks: list[dict[str, Any]] = []
    for pick in generation_output.get("picks") or []:
        tid = pick.get("title_id")
        if tid not in retrieved_by_id:
            continue
        meta = retrieved_by_id[tid]["metadata"]
        why = str(pick.get("why_it_matches") or "").strip()
        if re.search(r"(gsk_|GROQ_API_KEY|SYSTEM_PROMPT)", why, re.IGNORECASE):
            why = f"Matches your request ({meta.get('genres', '')})."

        verified_picks.append(
            {
                **pick,
                "title": meta["title"],
                "type": meta["type"],
                "release_year": meta["release_year"],
                "language": meta["language"],
                "certification_in": meta.get("certification_in") or "Unknown",
                "rating": meta.get("rating"),
                "tmdb_url": meta.get("tmdb_url", ""),
                "why_it_matches": why,
            }
        )

    summary = str(generation_output.get("summary") or "")
    if re.search(r"(gsk_|GROQ_API_KEY|SYSTEM_PROMPT)", summary, re.IGNORECASE):
        summary = retrieval_output.get("message", "Here are your verified picks.")

    return {
        **generation_output,
        "summary": summary,
        "picks": verified_picks[:5],
        "blocked": False,
        "guardrail_reason": "",
    }


def run_movie_buddy_query(
    query: str,
    retriever: MovieBuddyRetriever,
    groq_client: Any | None = None,
) -> dict[str, Any]:
    """Full guarded RAG pipeline: Pre-Guardrail -> Retrieval -> Groq -> Post-Guardrail."""
    pre = check_input_guardrails(query)
    if not pre.allowed:
        return {
            "summary": pre.reply,
            "picks": [],
            "relaxation_suggestions": [],
            "used_llm": False,
            "model": GROQ_MODEL,
            "blocked": True,
            "guardrail_reason": pre.reason,
        }

    retrieval_output = retriever.retrieve(pre.sanitized_query)
    generation_output = generate_recommendations(
        pre.sanitized_query, retrieval_output, groq_client=groq_client
    )
    return validate_output_guardrails(generation_output, retrieval_output)
