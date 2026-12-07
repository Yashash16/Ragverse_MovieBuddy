from pathlib import Path

from src.ingest.embed_and_index import get_chroma_collection, get_embedding_model

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "Data" / "chroma"


def test_chroma_collection_persisted_with_3000_titles():
    assert CHROMA_DIR.exists(), f"Missing ChromaDB directory: {CHROMA_DIR}"
    collection = get_chroma_collection(CHROMA_DIR)
    assert collection.count() == 3000


def test_chroma_query_returns_results_with_metadata():
    model = get_embedding_model()
    collection = get_chroma_collection(CHROMA_DIR)
    query_vec = next(model.embed(["suspenseful family thriller"])).tolist()
    res = collection.query(query_embeddings=[query_vec], n_results=5)
    assert len(res["ids"][0]) == 5
    assert "title" in res["metadatas"][0][0]
    assert "watch_options_json" in res["metadatas"][0][0]
