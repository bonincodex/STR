"""
Language preference management with persistence.

Provides a simple API to set and get user language preference, stored in
data/user_prefs.json. For Flask, this can be integrated with session and
cookies; here we keep a filesystem fallback suitable for CLI/tests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

SUPPORTED = {"en", "zh-CN"}
PREFS_PATH = Path("data/user_prefs.json")


def get_language(default: str = "en") -> str:
    try:
        if PREFS_PATH.exists():
            with open(PREFS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                lang = data.get("language", default)
                if lang in SUPPORTED:
                    return lang
    except Exception:
        pass
    return default


def set_language(locale: str) -> bool:
    if locale not in SUPPORTED:
        return False
    try:
        PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump({"language": locale}, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False