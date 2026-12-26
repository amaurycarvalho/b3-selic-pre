"""Testes do codec híbrido de taxas e da migration 3."""

from __future__ import annotations

import sqlite3

import pytest

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    from_hybrid,
    from_scaled,
    to_hybrid,
)
from b3_selic_pre.infrastructure.persistence.migrations import (
    DEFAULT_MIGRATIONS,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    decode_rate_literal,
    encode_rate_literal,
)
from b3_selic_pre.infrastructure.persistence.rate_validation import (
    validate_curve,
)


@pytest.mark.parametrize(
    ("literal", "scaled"),
    [("13,65", 1365), ("14,90", 1490), ("10.0", 1000)],
)
def test_hybrid_literal_roundtrip_preserves_original(literal, scaled):
    encoded_scaled, original = encode_rate_literal(literal)
    assert encoded_scaled == scaled
    assert original == literal
    assert decode_rate_literal(scaled, original) == literal


@pytest.mark.parametrize(
    "literal", ["13,655", "14.123", "NaN", "Infinity", "abc", "", "1,2,3"]
)
def test_invalid_hybrid_literal_is_rejected(literal):
    with pytest.raises(PersistenceValidationError):
        encode_rate_literal(literal)


def test_overflow_and_excess_scale_are_rejected():
    with pytest.raises(PersistenceValidationError):
        encode_rate_literal("999999999999999999999")
    with pytest.raises(PersistenceValidationError):
        encode_rate_literal("14,123")


def test_canonical_codec_semantics_remain_unchanged():
    from decimal import Decimal

    assert to_hybrid(Decimal("14.90"), 2) == (1490, "14.9")
    assert from_hybrid(1490, "14.9", 2) == Decimal("14.90")
    assert from_scaled(1490, 2) == Decimal("14.90")
    with pytest.raises(PersistenceValidationError):
        decode_rate_literal(1490, "14,91")


def test_validate_curve_rejects_empty_partial_and_duplicate(tmp_path):
    source_args = {
        "source": "GetList",
        "fetched_at": "2026-10-30T12:00:00+00:00",
    }
    with pytest.raises(PersistenceValidationError):
        validate_curve("2026-10-30", [], **source_args)
    with pytest.raises(PersistenceValidationError):
        validate_curve(
            "2026-10-30",
            [
                RateRecord(1, 1, "14,65"),
                RateRecord(1, 1, "14,66"),
            ],
            **source_args,
        )
    with pytest.raises(PersistenceValidationError):
        validate_curve(
            "2026-10-30",
            [RateRecord(1, 1, "14,123")],
            **source_args,
        )
    with pytest.raises(PersistenceValidationError):
        validate_curve(
            "2026-10-30",
            [RateRecord(1, 1, "14,65")],
            source="Other",
            fetched_at="2026-10-30T12:00:00+00:00",
        )


def test_migration_3_is_additive_idempotent_and_constrained(tmp_path):
    database = Database(tmp_path / "rates.db")
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 5
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 5
    with database.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 5
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "b3_selic_rates" in tables
        connection.execute(
            "INSERT INTO b3_selic_rates ("
            "reference_date, day_252, day_360, rate_scaled, rate_original, "
            "source, fetched_at, ttl_minutes"
            ") VALUES ('2026-10-30', 1, 1, 1465, '14,65', 'GetList', "
            "'2026-10-30T12:00:00+00:00', 360)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO b3_selic_rates ("
                "reference_date, day_252, day_360, rate_scaled, "
                "rate_original, source, fetched_at, ttl_minutes"
                ") VALUES ('2026-10-30', 1, 1, 1465, '14,65', "
                "'GetList', 'f', NULL)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO b3_selic_rates ("
                "reference_date, day_252, day_360, rate_scaled, "
                "rate_original, source, fetched_at, ttl_minutes"
                ") VALUES ('2026-10-30', 2, 2, 1465, '14,65', "
                "'Other', 'f', NULL)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO b3_selic_rates ("
                "reference_date, day_252, day_360, rate_scaled, "
                "rate_original, source, fetched_at, ttl_minutes"
                ") VALUES ('2026-10-30', 3, 3, 1465, '14,65', "
                "'GetList', 'f', 0)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO b3_selic_rates ("
                "reference_date, day_252, day_360, rate_scaled, "
                "rate_original, source, fetched_at, ttl_minutes"
                ") VALUES ('2026-10-30', -1, 1, 1465, '14,65', "
                "'GetList', 'f', NULL)"
            )
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 5
    with database.connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM b3_selic_rates"
        ).fetchone()
        assert row[0] == 1
