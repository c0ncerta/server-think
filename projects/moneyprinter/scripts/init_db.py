import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import init_db


def main() -> None:
    init_db()
    print("Database initialized.")


if __name__ == "__main__":
    main()
