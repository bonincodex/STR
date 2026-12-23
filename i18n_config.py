"""
Internationalization configuration and loader.

Loads translations from locales/*.json and provides runtime access with
fallback to English.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

_cache: Dict[str, Dict] = {}
_default_locale = "en"


def load_locale(locale: str) -> Dict:
    global _cache
    if locale in _cache:
        return _cache[locale]
    path = Path("locales") / f"{locale}.json"
    if not path.exists():
        # Fallback to default
        path = Path("locales") / f"{_default_locale}.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    _cache[locale] = data
    return data


def translate(locale: str, key_path: str, **kwargs) -> str:
    """Translate a key path like 'pages.dashboard.title'."""
    data = load_locale(locale)
    parts = key_path.split(".")
    cur = data
    for p in parts:
        cur = cur.get(p, {})
        if not isinstance(cur, (dict, str)):
            cur = {}
    if isinstance(cur, str):
        return cur.format(**kwargs)
    # Fallback to English if missing
    en = load_locale(_default_locale)
    cur = en
    for p in parts:
        cur = cur.get(p, {})
        if not isinstance(cur, (dict, str)):
            cur = {}
    return cur if isinstance(cur, str) else key_path