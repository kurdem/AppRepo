"""Natürliche Sortierung von Versionsnummern (24.002 < 25.001 < 25.10)."""

import re

_PART = re.compile(r"(\d+)|([A-Za-z]+)")


def version_key(version: str) -> tuple:
    key: list[tuple[int, int | str]] = []
    for num, text in _PART.findall(version or ""):
        key.append((1, int(num)) if num else (0, text.lower()))
    return tuple(key)
