import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import get_session_factory, reset_engine
from app.services.dataset_importer import import_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Twiggy Genie dataset into PostgreSQL.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=BACKEND_DIR.parent / "twiggy_genie_v1",
        help="Directory containing restaurants.(json|csv) and dishes.(json|csv)",
    )
    parser.add_argument(
        "--format",
        choices=["json", "csv"],
        default="json",
        help="Source file format to import",
    )
    args = parser.parse_args()

    session_factory = get_session_factory()
    db = session_factory()
    try:
        report = import_dataset(db=db, data_dir=args.data_dir, fmt=args.format)
    finally:
        db.close()
        reset_engine()

    print(json.dumps(report.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
