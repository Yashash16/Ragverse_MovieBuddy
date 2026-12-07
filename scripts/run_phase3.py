"""CLI entry point for Phase 3: Embed chunks and persist ChromaDB in Data/chroma."""

from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ingest.embed_and_index import index_chunks


def main() -> None:
    chunks_path = ROOT / "Data" / "processed" / "chunks.json"
    chroma_dir = ROOT / "Data" / "chroma"
    t0 = time.perf_counter()
    count = index_chunks(chunks_path, chroma_dir)
    elapsed = time.perf_counter() - t0
    print(f"Indexed {count} chunks into {chroma_dir} in {elapsed:.2f}s")


if __name__ == "__main__":
    main()
