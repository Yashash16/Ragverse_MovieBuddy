import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT / "Data" / "processed" / "chunks.json"


def test_chunks_count_and_unique_ids():
    assert CHUNKS_PATH.exists(), f"Missing {CHUNKS_PATH}"
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    assert len(chunks) == 3000
    ids = [c["id"] for c in chunks]
    assert len(set(ids)) == 3000
    assert all(isinstance(c["document"], str) and len(c["document"]) > 0 for c in chunks)


def test_chunk_metadata_chromadb_compatible():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    allowed_types = (str, int, float, bool)
    for chunk in chunks:
        meta = chunk["metadata"]
        assert isinstance(meta, dict)
        for key, val in meta.items():
            assert isinstance(val, allowed_types), (
                f"Chunk {chunk['id']} field {key} has invalid type {type(val)}"
            )
