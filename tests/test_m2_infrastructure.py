"""Testes dos adaptadores, snapshot, cache e housekeeping do M2."""

import io
import json
from datetime import UTC, datetime, timedelta

from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.infrastructure.m2.adapter import (
    CODIGO_M2_FALLBACK,
    CODIGO_M2_PRIMARIA,
    BcbM2Client,
)
from b3_selic_pre.infrastructure.m2.factory import (
    M2_FALLBACK_SOURCE,
    M2_NAMESPACE,
    M2_PRIMARY_SOURCE,
    build_m2_services,
)
from b3_selic_pre.infrastructure.m2.freshness import (
    is_fresh,
    snapshot_is_fresh,
)
from b3_selic_pre.infrastructure.m2.housekeeping import run_housekeeping
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache


class FakeOpener:
    def __init__(self, body=b""):
        self.body = body
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        return io.BytesIO(self.body)


def _quote(
    day: str,
    value: float,
    source: str = FONTE_M2_PRIMARIA,
    extraido: str = "2026-10-30T12:00:00+00:00",
):
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=source,
        metodo=METODO_M2,
        extraido_em=extraido,
    )


def test_m2_client_uses_primary_and_fallback_codes():
    body = json.dumps(
        [
            {"data": "01/09/2026", "valor": "7876587639"},
            {"data": "01/10/2026", "valor": "7910949081"},
        ]
    ).encode()
    primary_opener = FakeOpener(body)
    fallback_opener = FakeOpener(body)

    primary = BcbM2Client(
        opener=primary_opener, sleep=lambda _: None
    ).fetch_series("2026-09-01", "2026-10-01")
    fallback = BcbM2Client(
        opener=fallback_opener,
        sleep=lambda _: None,
        codigo=CODIGO_M2_FALLBACK,
        fonte=FONTE_M2_FALLBACK,
    ).fetch_series("2026-09-01", "2026-10-01")

    assert CODIGO_M2_PRIMARIA == 27810
    assert CODIGO_M2_FALLBACK == 27842
    assert "/bcdata.sgs.27810/dados" in primary_opener.requests[0][0].full_url
    assert "/bcdata.sgs.27842/dados" in fallback_opener.requests[0][0].full_url
    assert [quote.valor for quote in primary] == [7876587639, 7910949081]
    assert primary[0].unidade == UNIDADE_M2
    assert primary[0].origem == FONTE_M2_PRIMARIA
    assert fallback[0].origem == FONTE_M2_FALLBACK


def test_snapshot_roundtrip_preserves_m2_identity(tmp_path):
    cache = MarketRawCache(tmp_path)
    points = [_quote("2026-09-01", 1.0), _quote("2026-10-01", 2.0)]

    assert cache.write_snapshot(
        M2_PRIMARY_SOURCE,
        points,
        unidade=UNIDADE_M2,
        metodo=METODO_M2,
        source=FONTE_M2_PRIMARIA,
    )
    assert not cache.write_snapshot(
        M2_PRIMARY_SOURCE,
        points,
        unidade=UNIDADE_M2,
        metodo=METODO_M2,
        source=FONTE_M2_PRIMARIA,
    )

    payload = cache.read_snapshot(M2_PRIMARY_SOURCE)
    assert payload["source"] == FONTE_M2_PRIMARIA
    read = cache.read_snapshot_points(M2_PRIMARY_SOURCE, ativo=ATIVO_M2)
    assert [point.ativo for point in read] == [ATIVO_M2, ATIVO_M2]
    assert [point.valor for point in read] == [1.0, 2.0]


def test_housekeeping_keeps_twelve_years(tmp_path):
    cache = MarketRawCache(tmp_path)
    for source, fonte in (
        (M2_PRIMARY_SOURCE, FONTE_M2_PRIMARIA),
        (M2_FALLBACK_SOURCE, FONTE_M2_FALLBACK),
    ):
        cache.write_snapshot(
            source,
            [
                _quote("2010-01-01", 1.0, fonte),
                _quote("2016-01-01", 2.0, fonte),
                _quote("2026-10-01", 3.0, fonte),
            ],
            unidade=UNIDADE_M2,
            metodo=METODO_M2,
                source=fonte,
        )

    removed = run_housekeeping(cache, "2026-10-01", 12)

    assert removed[M2_PRIMARY_SOURCE] == ["2010-01-01"]
    assert removed[M2_FALLBACK_SOURCE] == ["2010-01-01"]
    for source in (M2_PRIMARY_SOURCE, M2_FALLBACK_SOURCE):
        kept = cache.read_snapshot_points(source, ativo=ATIVO_M2)
        assert [point.data for point in kept] == ["2016-01-01", "2026-10-01"]
        assert kept[0].unidade == UNIDADE_M2


def test_snapshot_freshness_current_month_and_closed_months(tmp_path):
    cache = MarketRawCache(tmp_path)
    now = datetime(2026, 10, 15, 12, tzinfo=UTC)
    points = [_quote("2026-10-01", 1.0)]
    cache.write_snapshot(
        M2_PRIMARY_SOURCE,
        points,
        unidade=UNIDADE_M2,
        metodo=METODO_M2,
        source=FONTE_M2_PRIMARIA,
    )
    payload = cache.read_snapshot(M2_PRIMARY_SOURCE)

    assert snapshot_is_fresh(payload, "2026-10-01", now, 7)
    assert is_fresh(cache, M2_PRIMARY_SOURCE, now, 7)

    payload["cached_at"] = (now - timedelta(days=8)).isoformat()
    assert not snapshot_is_fresh(payload, "2026-10-01", now, 7)
    assert snapshot_is_fresh(payload, "2026-09-01", now, 7)


def test_factory_wires_fakes_and_namespace(tmp_path):
    primary = object()
    fallback = object()
    services = build_m2_services(
        tmp_path, primary=primary, fallback=fallback
    )

    assert services.primary is primary
    assert services.fallback is fallback
    assert services.raw.cache_dir == tmp_path
    assert services.precompute.namespace == M2_NAMESPACE
    assert services.precompute.cache_dir == tmp_path


def test_factory_default_adapters_are_offline_safe():
    services = build_m2_services("/tmp/nao-usado-m2")

    assert services.primary is not None
    assert services.fallback is not None
    assert services.raw is not None
    assert services.precompute is not None
