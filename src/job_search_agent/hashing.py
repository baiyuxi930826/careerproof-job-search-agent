from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: str | Path) -> str:
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def hash_existing_paths(paths: Iterable[str | Path]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for item in paths:
        path = Path(item)
        hashes[str(path)] = sha256_file(path) if path.exists() and path.is_file() else "missing"
    return hashes


def combined_hash(values: dict[str, str]) -> str:
    lines = [f"{key}={values[key]}" for key in sorted(values)]
    return sha256_text("\n".join(lines))
