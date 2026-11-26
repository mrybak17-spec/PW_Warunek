import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # .../src/pw
PROJECT_DIR = PACKAGE_DIR.parents[1]  # project root (where pyproject.toml is)

# The database lives outside the source code, in <project>/local (ignored by Git).
# Set the PW_DATA_DIR environment variable to keep it somewhere else.
DATA_DIR = Path(os.environ.get("PW_DATA_DIR", PROJECT_DIR / "local"))
DB_PATH = DATA_DIR / "classes.db"

GRAMMAR_PATH = Path(__file__).with_name("grammar.txt")
