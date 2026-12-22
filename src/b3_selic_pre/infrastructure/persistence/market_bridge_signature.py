"""Assinatura barata do cache bruto de mercado por metadados de diretório."""

from __future__ import annotations

import hashlib
from pathlib import Path


def raw_signature(raw_dir: Path) -> str:
    """Hash file names/sizes/mtimes below ``raw_dir``."""
    if not raw_dir.exists():
        return ""
    entries: list[str] = []
    for path in sorted(raw_dir.rglob("*.json")):
        try:
            stat = path.stat()
        except OSError:
            continue
        entries.append(
            f"{path.relative_to(raw_dir)}|{stat.st_size}|{stat.st_mtime_ns}"
        )
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


def directory_stamp(raw_dir: Path | None) -> tuple[object, ...] | None:
    """Return a cheap stamp of the raw root and its immediate source dirs."""
    if raw_dir is None:
        return None
    try:
        root = raw_dir.stat()
        entries: list[tuple[object, ...]] = [
            ("", root.st_mtime_ns, root.st_ctime_ns, root.st_size)
        ]
        for entry in sorted(raw_dir.iterdir(), key=lambda item: item.name):
            if not entry.is_dir():
                continue
            stat = entry.stat()
            entries.append(
                (
                    entry.name,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                    stat.st_size,
                )
            )
    except OSError:
        return None
    return tuple(entries)


__all__ = ["directory_stamp", "raw_signature"]
