"""Utility helpers."""

from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime
from typing import Optional


def md5_hex(raw: str) -> str:
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def now_compact() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def sanitize_filename(name: str) -> str:
    name = name.strip()
    if not name:
        return "keyword"
    return re.sub(r'[\\/:*?"<>|]+', "_", name)


def collapse_text(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def sleep_ms(interval_ms: Optional[int]) -> None:
    if not interval_ms:
        return
    if interval_ms <= 0:
        return
    time.sleep(interval_ms / 1000.0)
