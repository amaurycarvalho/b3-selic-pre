"""Testes headless de view-model, gráfico e orientação do M2."""

import math
from datetime import date

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure

from b3_selic_pre.application.m2.indicators import compute_indicators
from b3_selic_pre.application.m2.payloads import empty_payload, m2_payload
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation.charts_m2 import render_m2
from b3_selic_pre.presentation.m2_chart_data import build_chart_data
from b3_selic_pre.presentation.m2_view_model import (
    EMPTY_MESSAGE,
    JANELA_LABELS,
    M2Options,
    build_view_model,
)


def _quote(day, value):
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=FONTE_M2_PRIMARIA,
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
                base + index * 20_000_000.0,
            )
        )
    return points


def _payload(points=None):
    points = points or _monthly()
    window = {"inicio": points[0].data, "fim": points[-1].data}
    return m2_payload(
        points,
        compute_indicators(points),
        window,
        "Fontes de mercado",
        "2026-10-30T00:00:00",
    )


def test_view_model_status_and_options():
    options = M2Options()
    assert options.janela == "1a"
    assert options.base100 is False
    options.set_janela("10a")
    options.set_base100(True)
    assert options.janela == "10a"
    assert options.base100 is True
    options.set_janela("2a")
    assert options.janela == "10a"
    assert JANELA_LABELS["6m"] == "6 meses"

    view = build_view_model(_payload(), M2Options())
    assert view.has_data
    assert "Último dado" in view.status_text
    assert "YoY" in view.status_text
    assert "Nível" in view.status_text
    assert view.latest_data_date == "2021-12-01"
    assert view.acumulado_janela is not None
    assert not view.empty_message


def test_view_model_empty_state_and_errors():
    view = build_view_model(
        empty_payload({"inicio": "", "fim": ""}),
        source_errors=("BCB SGS 27810: sem rede",),
    )
    assert not view.has_data
    assert view.empty_message == EMPTY_MESSAGE
    assert view.status_text == EMPTY_MESSAGE

    with_errors = build_view_model(
        _payload(), source_errors=("BCB SGS 27810: sem rede",)
    )
    assert "Fontes com falha" in with_errors.status_text


def test_chart_data_level_window_and_yoy():
    data = build_chart_data(_payload(), M2Options())
    assert not data.vazio
    assert data.unidade == "R$ trilhões"
    assert len(data.datas) == len(data.valores) == len(data.yoy)
    assert len(data.datas) == 13
    assert data.valores[-1] > data.valores[0]
    assert any(not math.isnan(value) for value in data.yoy)
    assert data.nivel_atual is not None
    assert data.var_12m is not None
    assert data.acumulado is not None


def test_chart_data_base100_and_empty():
    data = build_chart_data(_payload(), M2Options(base100=True))
    assert data.base100
    assert data.valores[0] == 100.0
    assert data.valores[-1] > 100.0
    assert "índice" in data.unidade

    long_window = build_chart_data(_payload(), M2Options(janela="10a"))
    assert len(long_window.datas) == len(_monthly())

    empty = build_chart_data(empty_payload({"inicio": "", "fim": ""}))
    assert empty.vazio
    assert empty.mensagem


def test_render_m2_smoke_without_display():
    figure = Figure()
    render_m2(figure, build_chart_data(_payload(), M2Options()))
    assert figure.axes

    empty_figure = Figure()
    render_m2(empty_figure, build_chart_data(empty_payload({})))
    assert empty_figure.axes


def test_orientation_sections_cover_the_m2_tab():
    import ast
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "b3_selic_pre"
        / "presentation"
        / "gui"
        / "m2_orientation.py"
    )
    tree = ast.parse(path.read_text(encoding="utf-8"))
    values = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        if target.id in ("ORIENTATION_SECTIONS", "TEXT_WIDTH"):
            values[target.id] = ast.literal_eval(node.value)

    titles = [title for title, _ in values["ORIENTATION_SECTIONS"]]
    body = " ".join(text for _, text in values["ORIENTATION_SECTIONS"])

    assert titles == [
        "Objetivo",
        "Responde a pergunta",
        "Indicadores envolvidos",
        "Como interpretar",
    ]
    assert "BCB SGS 27810" in body
    assert "27842" in body
    assert "base 100" in body
    assert "não é recomendação" in body


def test_shell_registers_monetario_between_cambio_and_feriados():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src" / "b3_selic_pre"
    source = (root / "presentation" / "gui" / "shell.py").read_text(
        encoding="utf-8"
    )

    assert "MonetarioTab" in source
    assert '"Monetário"' in source
    assert 'MONETARIO_TAB_ID = "monetario"' in source
    assert source.index("CAMBIO_TAB_ID") < source.index("MONETARIO_TAB_ID")
    assert source.index("MONETARIO_TAB_ID") < source.index("FERIADOS_TAB_ID")
    assert "_build_monetario" in source


def test_gui_dependencies_and_launch_wire_m2_services():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src" / "b3_selic_pre"
    dependencies = (
        root / "presentation" / "gui" / "dependencies.py"
    ).read_text(encoding="utf-8")
    launch = (root / "presentation" / "gui" / "launch.py").read_text(
        encoding="utf-8"
    )

    assert "m2_services" in dependencies
    assert "build_m2_services" in launch
    assert "monetario_tab" in launch


def test_monetario_tab_wires_lazy_load_and_controls():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src" / "b3_selic_pre"
    source = (
        root / "presentation" / "gui" / "monetario_tab.py"
    ).read_text(encoding="utf-8")

    assert "load_cache_only" in source
    assert "refresh(force=True)" in source
    assert "Combobox" in source
    assert "Base 100" in source
    assert "render_m2" in source
    assert "build_m2_orientation" in source
    assert "BUSY_TEXT" in source
    assert "hide_charts" in source and "show_charts" in source


def test_hover_registration_supports_x_mode_and_sharing():
    from b3_selic_pre.presentation.charts_hover import (
        HOVER_MODE_X,
        register_hover,
        share_hover,
    )

    figure = Figure()
    primary = figure.add_subplot(111)
    points = [(1.0, 2.0, "ponto")]
    register_hover(primary, points, mode=HOVER_MODE_X)

    assert primary._hover_points == points
    assert primary._hover_mode == HOVER_MODE_X
    assert primary._hover_origin is primary

    secondary = primary.twinx()
    share_hover(secondary, primary)

    assert secondary._hover_points == points
    assert secondary._hover_mode == HOVER_MODE_X
    assert secondary._hover_origin is primary


def test_render_m2_registers_x_hover_on_primary_and_secondary():
    from b3_selic_pre.presentation.charts_hover import HOVER_MODE_X

    figure = Figure()
    render_m2(figure, build_chart_data(_payload(), M2Options()))

    primary, secondary = figure.axes[0], figure.axes[1]
    assert primary._hover_points
    assert primary._hover_mode == HOVER_MODE_X
    assert secondary._hover_points == primary._hover_points
    assert secondary._hover_origin is primary
    text = primary._hover_points[-1][2]
    assert "M2" in text
    assert "YoY 12m" in text
