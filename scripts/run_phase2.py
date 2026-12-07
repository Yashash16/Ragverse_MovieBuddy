"""CLI entry point for Phase 2: Generate chunks.json from titles_enriched.json."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ingest.chunk_data import run_phase2


def main() -> None:
    enriched_path = ROOT / "Data" / "processed" / "titles_enriched.json"
    output_path = ROOT / "Data" / "processed" / "chunks.json"
    count = run_phase2(enriched_path, output_path)
    print(f"chunks.json: {count} chunks saved to {output_path}")


if __name__ == "__main__":
    main()
