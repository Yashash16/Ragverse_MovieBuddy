"""Phase 3: Embed chunks with FastEmbed (BAAI/bge-small-en-v1.5) and persist in ChromaDB."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"


def get_embedding_model(model_name: str = EMBEDDING_MODEL) -> TextEmbedding:
    """Load the local CPU ONNX FastEmbed model (no PyTorch, no API key)."""
    return TextEmbedding(model_name=model_name)


def get_chroma_collection(
    chroma_dir: Path, collection_name: str = COLLECTION_NAME
) -> chromadb.Collection:
    """Open or create the persistent ChromaDB collection with cosine similarity."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def index_chunks(
    chunks_path: Path,
    chroma_dir: Path,
    batch_size: int = 256,
) -> int:
    """Embed all chunks from chunks.json and upsert into persistent ChromaDB."""
    chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir)

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        ids = [c["id"] for c in batch]
        docs = [c["document"] for c in batch]
        metas = [c["metadata"] for c in batch]
        embeddings = [vec.tolist() for vec in model.embed(docs, batch_size=64)]
        collection.upsert(
            ids=ids,
            documents=docs,
            embeddings=embeddings,
            metadatas=metas,
        )

    return collection.count()
