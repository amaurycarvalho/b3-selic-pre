"""Housekeeping seguro dos artefatos derivados legados allowlisted."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.legacy_artifact_sources import (
    DOMAIN_LEGACY_ARTIFACTS,
    ArtifactFacts,
    default_cache_root,
    prune_empty_parents,
    scan_paths,
    valid_json_object,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    RawRetentionStore,
    VerifiedRaw,
    file_sha256,
    ttl_days_for,
    ttl_expired,
)


def _preserve(reason: str, relative: str) -> dict[str, object]:
    return {
        "path": relative,
        "action": "preserved",
        "reason": reason,
    }


def _entry_precheck(path: Path, relative: str) -> dict[str, object] | None:
    if path.is_symlink():
        return _preserve("symlink preservado", relative)
    if not path.is_file():
        return _preserve("tipo de entrada desconhecido", relative)
    if path.suffix == ".json" and not valid_json_object(path):
        return _preserve("arquivo corrompido preservado", relative)
    return None


def _stamp_state_entry(
    state: VerifiedRaw | None,
    digest: str,
    relative: str,
    store: RawRetentionStore,
    *,
    dry_run: bool,
    now: datetime,
    days: int,
) -> tuple[bool, dict[str, object]]:
    if state is None:
        if not dry_run:
            store.record(
                DOMAIN_LEGACY_ARTIFACTS,
                relative,
                digest,
                now.isoformat(timespec="seconds"),
            )
            return False, _preserve(
                "verificação registrada; aguardando prazo de graça",
                relative,
            )
        return True, _preserve(
            "elegível; seria verificado e aguardaria o prazo de graça",
            relative,
        )
    if state.verified_hash != digest:
        return False, _preserve(
            "arquivo modificado após verificação", relative
        )
    if not ttl_expired(state.verified_at, days, now=now):
        return False, _preserve("dentro do prazo de graça", relative)
    return True, {
        "path": relative,
        "action": "remove",
        "reason": "elegível e prazo de graça vencido",
    }


def _eligible_entry(
    path: Path,
    relative: str,
    facts: ArtifactFacts,
    store: RawRetentionStore,
    *,
    dry_run: bool,
    now: datetime,
    days: int,
) -> tuple[bool, dict[str, object]]:
    rejected = _entry_precheck(path, relative)
    if rejected is not None:
        return False, rejected
    equivalent, reason = facts.equivalent(relative)
    if not equivalent:
        return False, _preserve(
            f"equivalente normalizado ausente: {reason}", relative
        )
    digest = file_sha256(path)
    if digest is None:
        return False, _preserve("arquivo ilegível preservado", relative)
    state = store.get(DOMAIN_LEGACY_ARTIFACTS, relative)
    return _stamp_state_entry(
        state,
        digest,
        relative,
        store,
        dry_run=dry_run,
        now=now,
        days=days,
    )


def _process_entry(
    path: Path,
    relative: str,
    allowed: bool,
    facts: ArtifactFacts,
    store: RawRetentionStore,
    *,
    dry_run: bool,
    now: datetime,
    days: int,
    root: Path,
    removed: list[str],
) -> dict[str, object]:
    if not allowed:
        return _preserve("nome fora da allowlist", relative)
    eligible, entry = _eligible_entry(
        path,
        relative,
        facts,
        store,
        dry_run=dry_run,
        now=now,
        days=days,
    )
    if not eligible or dry_run:
        return entry
    try:
        path.unlink()
    except OSError:
        entry["action"] = "preserved"
        entry["reason"] = "falha ao remover arquivo"
        return entry
    store.delete(DOMAIN_LEGACY_ARTIFACTS, relative)
    prune_empty_parents(path, root)
    removed.append(relative)
    entry["action"] = "removed"
    return entry


def housekeeping_legacy_artifacts(
    cache_root: str | Path | None = None,
    *,
    database: Database | None = None,
    dry_run: bool = True,
    now: datetime | None = None,
    ttl_days: int | None = None,
    lock_path: str | Path | None = None,
) -> dict[str, object]:
    """Simulate or remove verified legacy artifacts under the domain lock."""
    root = (
        Path(cache_root)
        if cache_root is not None
        else default_cache_root()
    )
    selected_db = database or Database()
    current = now or datetime.now(UTC)
    days = ttl_days_for(DOMAIN_LEGACY_ARTIFACTS, ttl_days)
    lock_target = (
        Path(lock_path)
        if lock_path is not None
        else root.parent / f".{root.name}-legacy-artifacts.lock"
    )
    removed: list[str] = []
    entries: list[dict[str, object]] = []
    with action_lock(path=lock_target):
        facts = ArtifactFacts(selected_db)
        store = RawRetentionStore(selected_db, clock=lambda: current)
        for path, relative, allowed in scan_paths(root):
            entries.append(
                _process_entry(
                    path,
                    relative,
                    allowed,
                    facts,
                    store,
                    dry_run=dry_run,
                    now=current,
                    days=days,
                    root=root,
                    removed=removed,
                )
            )
    return {
        "dry_run": dry_run,
        "cache_root": str(root),
        "removed": removed,
        "entries": entries,
    }


__all__ = [
    "DOMAIN_LEGACY_ARTIFACTS",
    "housekeeping_legacy_artifacts",
]
