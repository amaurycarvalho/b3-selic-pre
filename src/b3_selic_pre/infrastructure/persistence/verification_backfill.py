"""Backfill idempotente de carimbos de verificação de dados persistidos."""

from __future__ import annotations

import json
from pathlib import Path

from b3_selic_pre.application.tesouro.ports import SOURCE_KEYS
from b3_selic_pre.infrastructure.calendar.storage import decode_year
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    load_entry as load_v2_rate_entry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    rate_cache_files,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    _records_match as rate_records_match,
)
from b3_selic_pre.infrastructure.persistence.rates_legacy_adapter import (
    load_legacy_entry,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_CALENDAR,
    DOMAIN_RATES,
    DOMAIN_TESOURO,
    RawRetentionStore,
    file_sha256,
    market_domain_for_source,
    now_iso,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteHolidayRepository,
    SqliteMarketRepository,
    SqliteRateRepository,
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.calendar_repository_legacy import (
    _same_year as same_calendar_year,
)
from b3_selic_pre.infrastructure.tesouro_btd_cache import CACHE_FILENAME
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache


def _stamp_if_absent(
    store: RawRetentionStore,
    domain: str,
    key: str,
    path: Path,
    verified_at: str,
) -> bool:
    if store.get(domain, key) is not None:
        return False
    digest = file_sha256(path)
    if digest is None:
        return False
    store.record(domain, key, digest, verified_at)
    return True


def _backfill_rates(
    store: RawRetentionStore,
    repository: object,
    directory: Path,
    verified_at: str,
) -> list[str]:
    stamped: list[str] = []
    for path in rate_cache_files(directory):
        entry = load_v2_rate_entry(path) or load_legacy_entry(path)
        if entry is None:
            continue
        existing = repository.read_curve(entry.date)  # type: ignore[attr-defined]
        if not rate_records_match(existing, entry):
            continue
        if _stamp_if_absent(
            store, DOMAIN_RATES, entry.date, path, verified_at
        ):
            stamped.append(entry.date)
    return stamped


def _backfill_calendar(
    store: RawRetentionStore,
    repository: object,
    directory: Path,
    verified_at: str,
) -> list[str]:
    stamped: list[str] = []
    if not directory.exists():
        return stamped
    for path in sorted(directory.glob("*.json")):
        try:
            year = int(path.stem)
        except ValueError:
            continue
        data = _load_calendar_json(path, year)
        stored = repository.read(year)  # type: ignore[attr-defined]
        if data is None or stored is None or not same_calendar_year(
            data, stored
        ):
            continue
        if _stamp_if_absent(
            store, DOMAIN_CALENDAR, str(year), path, verified_at
        ):
            stamped.append(str(year))
    return stamped


def _load_calendar_json(path: Path, year: int) -> object | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return decode_year(data, year)


def _market_file_valid(path: Path) -> bool:
    try:
        return isinstance(
            json.loads(path.read_text(encoding="utf-8")), dict
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False


def _backfill_market(
    store: RawRetentionStore,
    repository: object,
    raw_dir: Path,
    verified_at: str,
) -> list[str]:
    stamped: list[str] = []
    if not raw_dir.exists():
        return stamped
    for path in sorted(raw_dir.glob("*/*.json")):
        source = path.relative_to(raw_dir).parts[0]
        if not _market_file_valid(path):
            continue
        try:
            present = repository.has_source(source)  # type: ignore[attr-defined]
        except Exception:
            present = False
        if not present:
            continue
        key = path.relative_to(raw_dir).as_posix()
        if _stamp_if_absent(
            store,
            market_domain_for_source(source),
            key,
            path,
            verified_at,
        ):
            stamped.append(key)
    return stamped


def _tesouro_path(directory: Path, source_key: str) -> Path:
    if source_key == "estoque-btd":
        return directory / CACHE_FILENAME
    return TesouroCache(directory, resource=source_key).csv_path


def _stamp_tesouro_source(
    store: RawRetentionStore,
    repository: object,
    directory: Path,
    source_key: str,
    verified_at: str,
) -> str | None:
    path = _tesouro_path(directory, source_key)
    if not path.is_file():
        return None
    metadata = repository.metadata(source_key)  # type: ignore[attr-defined]
    digest = file_sha256(path)
    if (
        metadata is None
        or metadata.import_sha256 != digest
        or not repository.has_source(source_key)  # type: ignore[attr-defined]
    ):
        return None
    if source_key == "estoque-btd":
        key = "estoque-btd"
        return (
            key
            if _stamp_if_absent(
                store, DOMAIN_TESOURO, key, path, verified_at
            )
            else None
        )
    csv_key = f"{source_key}:csv"
    stamped = _stamp_if_absent(
        store, DOMAIN_TESOURO, csv_key, path, verified_at
    )
    metadata_path = TesouroCache(
        directory, resource=source_key
    ).metadata_path
    if metadata_path.is_file():
        _stamp_if_absent(
            store,
            DOMAIN_TESOURO,
            f"{source_key}:metadata",
            metadata_path,
            verified_at,
        )
    return csv_key if stamped else None


def _backfill_tesouro(
    store: RawRetentionStore,
    repository: object,
    directory: Path,
    verified_at: str,
) -> list[str]:
    stamped: list[str] = []
    for source_key in SOURCE_KEYS:
        key = _stamp_tesouro_source(
            store, repository, directory, source_key, verified_at
        )
        if key is not None:
            stamped.append(key)
    return stamped


def _select_path(
    explicit: str | Path | None,
    root: Path | None,
    relative: tuple[str, ...],
) -> Path | None:
    if explicit is not None:
        return Path(explicit)
    if root is None:
        return None
    return root.joinpath(*relative)


def _selected_repository(
    explicit: object | None, fallback: object
) -> object:
    return explicit if explicit is not None else fallback


def backfill_verifications(
    database: object,
    *,
    cache_root: str | Path | None = None,
    rates_dir: str | Path | None = None,
    market_dir: str | Path | None = None,
    calendar_dir: str | Path | None = None,
    tesouro_dir: str | Path | None = None,
    rates_repository: object | None = None,
    market_repository: object | None = None,
    calendar_repository: object | None = None,
    tesouro_repository: object | None = None,
    verified_at: str | None = None,
) -> dict[str, list[str]]:
    """Record missing stamps when raw files match persisted data."""
    root = Path(cache_root) if cache_root is not None else None
    stamp = verified_at or now_iso()
    store = RawRetentionStore(database)
    result: dict[str, list[str]] = {}
    rates_path = _select_path(rates_dir, root, ("rates",))
    if rates_path is not None:
        repo = _selected_repository(
            rates_repository, SqliteRateRepository(database)  # type: ignore[arg-type]
        )
        result["rates"] = _backfill_rates(store, repo, rates_path, stamp)
    market_path = _select_path(market_dir, root, ("market", "raw"))
    if market_path is not None:
        repo = _selected_repository(
            market_repository, SqliteMarketRepository(database)  # type: ignore[arg-type]
        )
        result["market"] = _backfill_market(
            store, repo, market_path, stamp
        )
    calendar_path = _select_path(
        calendar_dir, root, ("calendar", "holidays")
    )
    if calendar_path is not None:
        repo = _selected_repository(
            calendar_repository,
            SqliteHolidayRepository(
                database,  # type: ignore[arg-type]
                legacy_dir=calendar_path,
            ),
        )
        result["calendar"] = _backfill_calendar(
            store, repo, calendar_path, stamp
        )
    tesouro_path = _select_path(tesouro_dir, root, ("tesouro",))
    if tesouro_path is not None:
        repo = _selected_repository(
            tesouro_repository,
            SqliteTesouroRepository(database),  # type: ignore[arg-type]
        )
        result["tesouro"] = _backfill_tesouro(
            store, repo, tesouro_path, stamp
        )
    return result


__all__ = ["backfill_verifications"]
