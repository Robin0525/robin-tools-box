from __future__ import annotations

import re

_URL_PATTERN = re.compile(r"https?://[^\s`<>\"'，。；：！？、】【（）]+", re.IGNORECASE)
_TRAILING_PUNCTUATION = ".,;:!?)]}，。；：！？、】【）"


def extract_first_url(text: str) -> str | None:
    """Return the first HTTP(S) URL from clipboard text, if present."""
    match = _URL_PATTERN.search(text)
    if not match:
        return None
    return match.group(0).rstrip(_TRAILING_PUNCTUATION)
