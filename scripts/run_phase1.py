"""CLI entry point for Phase 1: Load and clean movie_buddy_starter_3000.xlsx."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ingest.clean_data import run_phase1


def main() -> None:
    xlsx_path = ROOT / "Data" / "movie_buddy_starter_3000.xlsx"
    output_dir = ROOT / "Data" / "processed"
    counts = run_phase1(xlsx_path, output_dir)
    for filename, count in counts.items():
        print(f"{filename}: {count} rows")


if __name__ == "__main__":
    main()
