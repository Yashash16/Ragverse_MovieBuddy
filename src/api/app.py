"""Phase 7: Lightweight FastAPI server connecting UI/index.html to Phase 6."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.guardrails.guardrails import run_movie_buddy_query
from src.retrieval.retriever import MovieBuddyRetriever

ROOT = Path(__file__).resolve().parent.parent.parent
UI_INDEX = ROOT / "UI" / "index.html"
CHROMA_DIR = ROOT / "Data" / "chroma"


class RecommendRequest(BaseModel):
    query: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load singleton retriever once at startup to fit Render's 512 MB RAM budget."""
    app.state.retriever = MovieBuddyRetriever(CHROMA_DIR)
    yield


app = FastAPI(title="Movie Buddy", lifespan=lifespan)


@app.get("/", include_in_schema=False)
def serve_ui() -> FileResponse:
    """Serve the single-page UI."""
    return FileResponse(UI_INDEX)


@app.get("/health")
def health() -> dict[str, Any]:
    """Render health check endpoint."""
    retriever: MovieBuddyRetriever = app.state.retriever
    return {
        "status": "ok",
        "indexed_titles": retriever.collection.count(),
    }


@app.post("/api/recommend")
def recommend(payload: RecommendRequest) -> dict[str, Any]:
    """Run the guarded Phase 6 RAG pipeline and return grounded picks."""
    retriever: MovieBuddyRetriever = app.state.retriever
    return run_movie_buddy_query(payload.query, retriever)
