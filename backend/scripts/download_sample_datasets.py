"""CLI helper to download and ingest the authentic UCI Household Electric Power Consumption dataset."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.services.dataset_service import download_and_ingest_uci_dataset
from app.services.seed_service import seed_initial_data


def main() -> None:
    max_rows = int(sys.argv[1]) if len(sys.argv) > 1 else 25000
    with SessionLocal() as db:
        seed_initial_data(db)
        print(f"Downloading & ingesting up to {max_rows} authentic UCI rows...")
        result = download_and_ingest_uci_dataset(db=db, max_rows=max_rows)
        print("UCI dataset ingested successfully:", result)


if __name__ == "__main__":
    main()
