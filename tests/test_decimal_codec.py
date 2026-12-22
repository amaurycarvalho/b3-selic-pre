"""Testes do codec decimal, registro de escalas e uso em SQL."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

import pytest

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    INT64_MAX,
    INT64_MIN,
    ROUNDING_POLICY,
    DecimalCodecError,
    from_hybrid,
    from_scaled,
    from_text,
    quantize_explicit,
    scale_for,
    to_hybrid,
    to_scaled,
    to_text,
    validate_scale,
)
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction


@pytest.mark.parametrize(
    "value,scale",
    [
        (Decimal("0"), 0),
        (Decimal("0.00"), 2),
        (Decimal("-0.00"), 2),
        (Decimal("14.90"), 2),
        (Decimal("-14.90"), 2),
        (Decimal("1.2345"), 4),
        (Decimal("100000.01"), 2),
        (Decimal("1E-20"), 20),
        (Decimal("1.5E+3"), 2),
    ],
)
def test_scaled_round_trip(value, scale):
    scaled = to_scaled(value, scale)
    assert scaled is not None
    assert from_scaled(scaled, scale) == value


@pytest.mark.parametrize(
    "value",
    [
        Decimal("0"),
        Decimal("-0.00"),
        Decimal("14.90"),
        Decimal("-14.90"),
        Decimal("123456789.123456"),
        Decimal("1E-20"),
        Decimal("1E+20"),
        Decimal("1.2300"),
    ],
)
def test_text_round_trip(value):
    text = to_text(value)
    assert isinstance(text, str)
    assert "e" not in text.casefold()
    assert from_text(text) == value


def test_none_is_preserved_in_all_representations():
    assert to_scaled(None, 2) is None
    assert from_scaled(None, 2) is None
    assert to_text(None) is None
    assert from_text(None) is None
    assert to_hybrid(None, 2) == (None, None)
    assert from_hybrid(None, None, 2) is None


def test_int64_boundaries_are_accepted_and_overflow_rejected():
    assert to_scaled(Decimal(INT64_MIN), 0) == INT64_MIN
    assert to_scaled(Decimal(INT64_MAX), 0) == INT64_MAX
    assert from_scaled(INT64_MIN, 0) == Decimal(INT64_MIN)
    with pytest.raises(DecimalCodecError, match="int64"):
        to_scaled(Decimal(INT64_MAX) + Decimal(1), 0)
    with pytest.raises(DecimalCodecError, match="int64"):
        to_scaled(Decimal("999999999999999999999"), 2)
    with pytest.raises(DecimalCodecError):
        from_scaled(INT64_MAX + 1, 0)


def test_precision_above_scale_is_rejected_without_rounding():
    with pytest.raises(DecimalCodecError, match="escala"):
        to_scaled(Decimal("1.234"), 2)
    with pytest.raises(DecimalCodecError, match="escala"):
        to_scaled(Decimal("1E-20"), 2)
    with pytest.raises(DecimalCodecError, match="escala"):
        to_scaled(Decimal("1E+30"), 2)


def test_non_finite_and_float_are_rejected():
    for value in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
        with pytest.raises(DecimalCodecError):
            to_scaled(value, 2)
        with pytest.raises(DecimalCodecError):
            to_text(value)
    with pytest.raises(DecimalCodecError, match="float"):
        to_scaled(1.25, 2)  # type: ignore[arg-type]
    with pytest.raises(DecimalCodecError):
        from_scaled(1.5, 2)  # type: ignore[arg-type]
    with pytest.raises(DecimalCodecError):
        from_text("NaN")


def test_invalid_scales_are_rejected():
    for scale in (-1, True, 1.5, "2"):
        with pytest.raises(DecimalCodecError):
            validate_scale(scale)
    with pytest.raises(DecimalCodecError):
        to_scaled(Decimal("1"), -1)


def test_scale_registry_resolves_fields_and_market_series():
    assert ROUNDING_POLICY == "reject"
    assert scale_for("tesouro.venda.pu") == 6
    assert scale_for("tesouro.resgate.pu") == 6
    assert scale_for("tesouro.estoque.pu") == 6
    assert scale_for("tesouro.venda.quantidade") == 2
    assert scale_for("tesouro.estoque_btd.valor_estoque") == 2
    assert scale_for("b3_selic_rates.rate") == 2
    assert scale_for("market_series", "usd_brl") == 4
    with pytest.raises(DecimalCodecError):
        scale_for("unknown.field")
    with pytest.raises(DecimalCodecError):
        scale_for("market_series")
    with pytest.raises(DecimalCodecError):
        scale_for("market_series", "unknown-series")


def test_pu_six_decimal_scale_round_trip_and_rejection():
    scale = scale_for("tesouro.venda.pu")
    value = Decimal("15000.123456")
    scaled = to_scaled(value, scale)
    assert scaled == 15000123456
    assert from_scaled(scaled, scale) == value
    with pytest.raises(DecimalCodecError, match="escala"):
        to_scaled(Decimal("15000.1234567"), scale)


def test_explicit_rounding_requires_mode():
    assert quantize_explicit(
        Decimal("1.235"), 2, rounding=ROUND_HALF_UP
    ) == Decimal("1.24")
    with pytest.raises(TypeError):
        quantize_explicit(Decimal("1.235"), 2)


def test_hybrid_encoding_and_inconsistency_detection():
    scaled, original = to_hybrid(Decimal("14.90"), 2)
    assert scaled == 1490
    assert original == "14.9"
    assert from_hybrid(scaled, original, 2) == Decimal("14.90")
    with pytest.raises(DecimalCodecError):
        from_hybrid(1490, "14.91", 2)
    with pytest.raises(DecimalCodecError):
        from_hybrid(1490, None, 2)


def test_codec_in_temporary_repository_sql_order_sum_and_hybrid(tmp_path):
    database = Database(tmp_path / "rates.db")
    apply_migrations(
        database,
        (
            Migration(
                1,
                (
                    "CREATE TABLE rates ("
                    "id INTEGER PRIMARY KEY, "
                    "value_scaled INTEGER NOT NULL, "
                    "value_original TEXT NOT NULL)",
                ),
            ),
        ),
    )
    scale = scale_for("b3_selic_rates.rate")
    values = [Decimal("14.90"), Decimal("10.05"), Decimal("-2.50")]
    with transaction(database) as connection:
        for index, value in enumerate(values):
            scaled, original = to_hybrid(value, scale)
            connection.execute(
                "INSERT INTO rates (id, value_scaled, value_original) "
                "VALUES (?, ?, ?)",
                (index, scaled, original),
            )
    with database.connection() as connection:
        ordered = connection.execute(
            "SELECT id, value_scaled, value_original "
            "FROM rates ORDER BY value_scaled"
        ).fetchall()
        total_scaled = connection.execute(
            "SELECT SUM(value_scaled) FROM rates"
        ).fetchone()[0]
        count = connection.execute("SELECT COUNT(*) FROM rates").fetchone()[0]
    decoded = [
        from_hybrid(row[1], row[2], scale) for row in ordered
    ]
    assert decoded == sorted(values)
    assert all(row[0] != "AVG" for row in ordered)
    total = from_scaled(total_scaled, scale)
    assert total == sum(values, Decimal("0"))
    assert total / Decimal(count) == Decimal("7.483333333333333333333333333")
