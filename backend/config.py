import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)
CATALOG = ROOT / "products.json"
FRONTEND = ROOT / "frontend" / "dist"
MODEL_DIR = ROOT / "data" / "models" / "minilm"
INDEX_DIR = ROOT / "data" / "indexes"


def enabled(name: str) -> bool:
    return os.getenv(name, "true").strip().lower() in {"on", "true", "yes", "1"}
