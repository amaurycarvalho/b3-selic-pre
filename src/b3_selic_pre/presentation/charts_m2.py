"""Renderizador matplotlib da aba Monetário (M2)."""

from __future__ import annotations

import math
import textwrap
from datetime import datetime
from typing import TYPE_CHECKING

from b3_selic_pre.presentation.chart_layout import apply_tight_layout
from b3_selic_pre.presentation.charts_hover import (
    HOVER_MODE_X,
    HoverPoint,
    register_hover,
    share_hover,
)
from b3_selic_pre.presentation.m2_chart_data import M2ChartData

if TYPE_CHECKING:
    from matplotlib.figure import Figure

_LINE_COLOR = "#1f4e79"
_YOY_COLOR = "#c0392b"


def _dates(values: tuple[str, ...]) -> list[datetime]:
    parsed: list[datetime] = []
    for value in values:
        try:
            parsed.append(datetime.fromisoformat(value))
        except ValueError:
            continue
    return parsed


def _empty(fig: Figure, message: str) -> None:
    fig.clf()
    ax = fig.add_subplot(111)
    ax.text(
        0.5,
        0.5,
        message,
        ha="center",
        va="center",
        transform=ax.transAxes,
        fontsize=12,
        color="gray",
    )
    ax.set_axis_off()
    apply_tight_layout(fig, context="M2: vazio", pad=0.4)


def _draw_series(ax: object, data: M2ChartData) -> None:
    dates = _dates(data.datas)
    values = list(data.valores)[: len(dates)]
    if not dates:
        return
    label = "M2 (base 100)" if data.base100 else "M2"
    ax.plot(dates, values, color=_LINE_COLOR, linewidth=1.5, label=label)
    if values:
        ax.fill_between(
            dates,
            [min(values)] * len(dates),
            values,
            color=_LINE_COLOR,
            alpha=0.10,
        )
    ax.set_ylabel(data.unidade, fontsize=8)


def _draw_yoy(ax: object, data: M2ChartData) -> None:
    dates = _dates(data.datas)
    yoy = list(data.yoy)[: len(dates)]
    if not dates or all(math.isnan(value) for value in yoy):
        return
    ax.plot(
        dates,
        yoy,
        color=_YOY_COLOR,
        linewidth=1.0,
        linestyle="--",
        label="YoY 12m (%)",
    )
    ax.set_ylabel("YoY 12m (%)", fontsize=8, color=_YOY_COLOR)
    ax.tick_params(axis="y", labelsize=7, colors=_YOY_COLOR)


def _footer(data: M2ChartData) -> str:
    parts: list[str] = [f"Janela: {data.janela_label}"]
    if data.nivel_atual is not None:
        parts.append(f"Nível: R$ {data.nivel_atual:.2f} tri")
    if data.var_12m is not None:
        parts.append(f"YoY 12m: {data.var_12m:.1f}%")
    if data.acumulado is not None:
        parts.append(f"Acumulado na janela: {data.acumulado:.1f}%")
    parts.append("Fonte: BCB SGS 27810 (fallback 27842).")
    return " • ".join(parts)


def _hover_points(data: M2ChartData) -> list[HoverPoint]:
    from matplotlib.dates import date2num

    dates = _dates(data.datas)
    values = list(data.valores)[: len(dates)]
    yoy = list(data.yoy)[: len(dates)]
    points: list[HoverPoint] = []
    for index, (day, value) in enumerate(zip(dates, values)):
        lines = [f"{day:%d/%m/%Y} — M2: {value:.2f} {data.unidade}"]
        if index < len(yoy) and not math.isnan(yoy[index]):
            lines.append(f"YoY 12m: {yoy[index]:.1f}%")
        points.append((date2num(day), value, "\n".join(lines)))
    return points


def render_m2(fig: Figure, data: M2ChartData) -> None:
    """Render the M2 line chart with the 12-month variation on a second axis."""
    if data.vazio or not data.datas:
        _empty(fig, data.mensagem or "Sem dados para exibir.")
        return
    fig.clf()
    grid = fig.add_gridspec(2, 1, height_ratios=[4, 0.7])
    ax = fig.add_subplot(grid[0, 0])
    _draw_series(ax, data)
    secondary = ax.twinx()
    _draw_yoy(secondary, data)
    register_hover(ax, _hover_points(data), mode=HOVER_MODE_X)
    share_hover(secondary, ax)
    ax.set_title("Agregado Monetário M2", fontsize=10, loc="left")
    ax.grid(True, alpha=0.25)
    ax.tick_params(axis="x", labelrotation=30, labelsize=7)
    handles, labels = ax.get_legend_handles_labels()
    secondary_handles, secondary_labels = secondary.get_legend_handles_labels()
    if handles or secondary_handles:
        ax.legend(
            handles + secondary_handles,
            labels + secondary_labels,
            loc="best",
            fontsize=7,
            frameon=False,
        )
    footer = fig.add_subplot(grid[1, 0])
    footer.set_axis_off()
    footer.text(
        0.0,
        0.5,
        textwrap.fill(_footer(data), width=110),
        fontsize=7,
        va="center",
        transform=footer.transAxes,
    )
    apply_tight_layout(fig, context="M2: render_m2", pad=0.4)


__all__ = ["render_m2"]
