"""Testes headless do controlador da aba Monetário (M2)."""

from datetime import date, datetime

from b3_selic_pre.application.m2.config import M2Config
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.infrastructure.m2.factory import (
    M2_FALLBACK_SOURCE,
    M2_PRIMARY_SOURCE,
    build_m2_services,
)
from b3_selic_pre.presentation.monetario_tab import M2TabController


class FakeSource:
    def __init__(self, points=None, fail=False):
        self.points = points or []
        self.fail = fail
        self.calls = []

    def fetch_series(self, inicio, fim):
        self.calls.append((inicio, fim))
        if self.fail:
            raise OSError("sem rede")
        return [point for point in self.points if inicio <= point.data <= fim]


def _quote(day, value, source=FONTE_M2_PRIMARIA):
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=source,
        metodo=METODO_M2,
        extraido_em="2026-10-30T12:00:00+00:00",
    )


def _monthly(count=24, start="2020-01-01", base=5_000_000_000.0):
    year, month = (int(part) for part in start.split("-")[:2])
    points = []
    for index in range(count):
        total = year * 12 + month - 1 + index
        current_year, month_index = divmod(total, 12)
        points.append(
            _quote(
                date(current_year, month_index + 1, 1).isoformat(),
                base + index * 10_000_000.0,
            )
        )
    return points


class _Clock:
    def __init__(self, value="2026-10-30T12:00:00+00:00"):
        self.value = datetime.fromisoformat(value)

    def __call__(self):
        return self.value


def _controller(tmp_path, primary=None, fallback=None, now=None):
    primary_source = primary if primary is not None else FakeSource()
    fallback_source = fallback if fallback is not None else FakeSource()
    services = build_m2_services(
        tmp_path, primary=primary_source, fallback=fallback_source
    )
    return (
        M2TabController(services, now=now or _Clock()),
        services,
        primary_source,
        fallback_source,
    )


def test_cache_only_empty_returns_empty_state_without_network(tmp_path):
    controller, _, primary, fallback = _controller(
        tmp_path, FakeSource(fail=True), FakeSource(fail=True)
    )

    payload = controller.load_cache_only()

    assert payload["serie"]["itens"] == []
    assert payload["latest_data_date"] is None
    assert primary.calls == []
    assert fallback.calls == []


def test_cache_only_builds_from_snapshots_offline(tmp_path):
    controller, services, primary, fallback = _controller(
        tmp_path, FakeSource(fail=True), FakeSource(fail=True)
    )
    points = _monthly()
    services.raw.write_snapshot(
        M2_PRIMARY_SOURCE,
        points,
        unidade=UNIDADE_M2,
        metodo=METODO_M2,
        source=FONTE_M2_PRIMARIA,
    )

    payload = controller.load_cache_only()

    assert payload["serie"]["itens"]
    assert payload["latest_data_date"] == points[-1].data
    assert payload["indicadores"]["nivel_atual"]
    assert primary.calls == []
    assert fallback.calls == []
    assert not (tmp_path / "m2").exists()


def test_refresh_fetches_both_and_primary_wins(tmp_path):
    primary_points = [
        _quote("2026-09-01", 2.0),
        _quote("2026-10-01", 30.0),
    ]
    fallback_points = [
        _quote("2026-08-01", 1.0, FONTE_M2_FALLBACK),
        _quote("2026-10-01", 99.0, FONTE_M2_FALLBACK),
    ]
    controller, services, primary, fallback = _controller(
        tmp_path,
        FakeSource(primary_points),
        FakeSource(fallback_points),
    )

    payload = controller.refresh(force=True)

    assert primary.calls and fallback.calls
    by_date = {
        item["data"]: item for item in payload["serie"]["itens"]
    }
    assert by_date["2026-08-01"]["valor"] == 1.0
    assert by_date["2026-10-01"]["valor"] == 30.0
    assert payload["erros_fontes"] == []
    assert not (tmp_path / "m2").exists()

    primary.calls.clear()
    fallback.calls.clear()
    reused = controller.refresh(force=False)
    assert reused["hash"] == payload["hash"]
    assert primary.calls == []
    assert fallback.calls == []


def test_refresh_invalidates_artifact_on_value_change(tmp_path):
    points = _monthly()
    primary = FakeSource(points)
    controller, services, _, _ = _controller(
        tmp_path, primary, FakeSource()
    )
    first = controller.refresh(force=True)

    primary.points = [
        *points[:-1],
        _quote(points[-1].data, points[-1].valor + 1_000_000.0),
    ]
    second = controller.refresh(force=True)

    assert first["hash"] != second["hash"]
    assert not (tmp_path / "m2").exists()


def test_refresh_keeps_state_on_network_failure(tmp_path):
    points = _monthly()
    controller, services, primary, fallback = _controller(
        tmp_path, FakeSource(points), FakeSource()
    )
    first = controller.refresh(force=True)

    primary.fail = True
    fallback.fail = True
    second = controller.refresh(force=True)

    assert second["hash"] == first["hash"]
    assert second["serie"]["itens"] == first["serie"]["itens"]
    assert second["erros_fontes"]


def test_primary_failure_uses_fallback_and_reports(tmp_path):
    fallback_points = [
        _quote("2026-09-01", 1.0, FONTE_M2_FALLBACK),
        _quote("2026-10-01", 2.0, FONTE_M2_FALLBACK),
    ]
    controller, _, primary, fallback = _controller(
        tmp_path,
        FakeSource(fail=True),
        FakeSource(fallback_points),
    )

    payload = controller.refresh(force=True)

    assert payload["serie"]["itens"]
    assert all(
        item["origem"] == FONTE_M2_FALLBACK
        for item in payload["serie"]["itens"]
    )
    assert any("27810" in error for error in payload["erros_fontes"])
    assert primary.calls and fallback.calls


def test_refresh_prunes_points_outside_twelve_years(tmp_path):
    points = [
        _quote("2010-01-01", 1.0),
        _quote("2016-01-01", 2.0),
        _quote("2026-10-01", 3.0),
    ]
    controller, services, _, _ = _controller(
        tmp_path, FakeSource(points), FakeSource()
    )

    controller.refresh(force=True)

    kept = services.raw.read_snapshot_points(
        M2_PRIMARY_SOURCE, ativo=ATIVO_M2
    )
    assert [point.data for point in kept] == ["2016-01-01", "2026-10-01"]


def test_closed_month_is_immutable_without_force(tmp_path):
    points = [
        _quote("2026-08-01", 1.0),
        _quote("2026-09-01", 2.0),
    ]
    fallback_points = [
        _quote("2026-08-01", 3.0, FONTE_M2_FALLBACK),
        _quote("2026-09-01", 4.0, FONTE_M2_FALLBACK),
    ]
    controller, services, primary, fallback = _controller(
        tmp_path, FakeSource(points), FakeSource(fallback_points)
    )
    controller.refresh(force=True)
    primary.calls.clear()
    fallback.calls.clear()

    controller.refresh(force=False)

    assert primary.calls == []
    assert fallback.calls == []


def test_config_defaults_window_to_one_year(tmp_path):
    controller, _, _, _ = _controller(tmp_path)
    assert controller.config.janela == "1a"
    assert M2Config().meses() == 12
    assert M2_FALLBACK_SOURCE == "bcb_sgs_27842"


def test_refresh_after_raw_expiry_uses_repository_for_freshness_and_start(
    tmp_path,
):
    stale = MarketQuote(
        data="2026-10-01",
        ativo=ATIVO_M2,
        valor=10.0,
        unidade=UNIDADE_M2,
        origem=FONTE_M2_PRIMARIA,
        metodo=METODO_M2,
        extraido_em="2026-10-01T12:00:00+00:00",
    )
    primary = FakeSource([stale])
    controller, services, _, _ = _controller(
        tmp_path,
        primary,
        FakeSource(),
        now=_Clock("2026-10-30T12:00:00+00:00"),
    )
    first = controller.refresh(force=True)
    assert first["latest_data_date"] == "2026-10-01"
    import shutil

    shutil.rmtree(tmp_path / "raw")
    updated = MarketQuote(
        data="2026-10-01",
        ativo=ATIVO_M2,
        valor=30.0,
        unidade=UNIDADE_M2,
        origem=FONTE_M2_PRIMARIA,
        metodo=METODO_M2,
        extraido_em="2026-10-30T12:00:00+00:00",
    )
    primary.points = [updated]
    primary.calls.clear()

    second = controller.refresh(force=False)

    assert primary.calls == [("2026-09-01", "2026-10-30")]
    assert second["serie"]["itens"][-1]["valor"] == 30.0
    assert (
        services.repository.read_observations(
            "m2", source_key=M2_PRIMARY_SOURCE
        )[0].value
        == 30
    )
