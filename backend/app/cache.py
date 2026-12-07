from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parents[1] / "cache"


def make_cache_key(claim_id: str | None, text: str) -> str:
    if claim_id:
        return claim_id
    return "hash_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _cache_path(key: str, stage: str) -> Path:
    safe_key = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in key)
    return CACHE_DIR / safe_key / f"{stage}.json"


def get_cached(key: str, stage: str) -> Any | None:
    path = _cache_path(key, stage)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def set_cached(key: str, stage: str, data: Any) -> None:
    path = _cache_path(key, stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
