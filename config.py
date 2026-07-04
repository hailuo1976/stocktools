"""Configuration: API tokens, feature flags, and output paths.

Token resolution order for tushare:
    1. ``TUSHARE_TOKEN`` environment variable
    2. ``.env`` file in the project root (key=value lines)

akshare needs no token.
"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

ENV_FILE = PROJECT_ROOT / ".env"


def _load_dotenv() -> None:
    """Tiny .env loader — avoids pulling in python-dotenv as a dependency."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


# --- tushare ---------------------------------------------------------------
TUSHARE_TOKEN: str = os.environ.get("TUSHARE_TOKEN", "")
TUSHARE_AVAILABLE: bool = bool(TUSHARE_TOKEN)


# --- demo parameters -------------------------------------------------------
DEFAULT_STOCK = "600519"        # Kweichow Moutai
DEFAULT_INDEX = "000001"        # SSE Composite Index
START_DATE = "20240101"
END_DATE = "20240630"


def banner(text: str, char: str = "=") -> None:
    width = 72
    print()
    print(char * width)
    print(text.center(width))
    print(char * width)
