"""Rótulos interativos (hover) para os gráficos analíticos."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from matplotlib.axes import Axes

HoverPoint = tuple[float, float, str]
Canvas = Any
Event = Any
Transform = Any

HOVER_MODE_POINT = "point"
HOVER_MODE_X = "x"
_THRESHOLD_PX = 20
_X_THRESHOLD_PX = 24


def register_hover(
    ax: Axes,
    points: list[HoverPoint],
    mode: str = HOVER_MODE_POINT,
) -> None:
    """Attach hover points and a lookup mode to an axes."""
    ax._hover_points = points  # type: ignore[attr-defined]
    ax._hover_mode = mode  # type: ignore[attr-defined]
    ax._hover_origin = ax  # type: ignore[attr-defined]


def share_hover(target: Axes, origin: Axes) -> None:
    """Share ``origin`` hover data with a twinned axes."""
    target._hover_points = getattr(  # type: ignore[attr-defined]
        origin, "_hover_points", None
    )
    target._hover_mode = getattr(  # type: ignore[attr-defined]
        origin, "_hover_mode", HOVER_MODE_POINT
    )
    target._hover_origin = getattr(  # type: ignore[attr-defined]
        origin, "_hover_origin", origin
    )


class HoverTooltip:
    """Mostra o conteúdo do ponto de dados mais próximo do cursor."""

    def __init__(self: HoverTooltip, canvas: Canvas) -> None:
        """Connect the hover handler to the matplotlib canvas."""
        self.canvas = canvas
        self._annotation = None
        self._last_key: tuple[float, float, str] | None = None
        self._cid = canvas.mpl_connect("motion_notify_event", self._on_motion)

    def _on_motion(self: HoverTooltip, event: Event) -> None:
        if event.inaxes is None or event.xdata is None or event.ydata is None:
            self._hide()
            return
        points = getattr(event.inaxes, "_hover_points", None)
        if not points:
            self._hide()
            return
        origin = getattr(event.inaxes, "_hover_origin", event.inaxes)
        mode = getattr(event.inaxes, "_hover_mode", HOVER_MODE_POINT)
        transform = origin.transData
        nearest = _nearest(transform, points, event, mode)
        if _distance_px(transform, nearest, event, mode) > _threshold(mode):
            self._hide()
            return
        if nearest != self._last_key:
            self._last_key = nearest
            self._show(origin, nearest)

    def _show(self: HoverTooltip, ax: Axes, point: HoverPoint) -> None:
        if self._annotation is None or self._annotation.axes is not ax:
            self._annotation = ax.annotate(
                point[2],
                xy=(point[0], point[1]),
                xytext=(10, 10),
                textcoords="offset points",
                fontsize=8,
                bbox={
                    "boxstyle": "round,pad=0.3",
                    "fc": "#ffffe0",
                    "ec": "#888888",
                    "alpha": 0.95,
                },
                arrowprops={
                    "arrowstyle": "-",
                    "color": "#888888",
                    "shrinkA": 0,
                    "shrinkB": 0,
                },
                zorder=10,
            )
        else:
            self._annotation.xy = (point[0], point[1])
            self._annotation.set_text(point[2])
            self._annotation.set_visible(True)
        self.canvas.draw_idle()

    def _hide(self: HoverTooltip) -> None:
        if self._annotation is None or not self._annotation.get_visible():
            return
        self._annotation.set_visible(False)
        self._last_key = None
        self.canvas.draw_idle()


def _threshold(mode: str) -> float:
    return _X_THRESHOLD_PX if mode == HOVER_MODE_X else _THRESHOLD_PX


def _nearest(
    transform: Transform,
    points: list[HoverPoint],
    event: Event,
    mode: str,
) -> HoverPoint:
    if mode == HOVER_MODE_X:
        return min(
            points,
            key=lambda point: abs(
                transform.transform((point[0], point[1]))[0] - event.x
            ),
        )
    return min(
        points,
        key=lambda point: _distance_px(transform, point, event, mode),
    )


def _distance_px(
    transform: Transform,
    point: HoverPoint,
    event: Event,
    mode: str = HOVER_MODE_POINT,
) -> float:
    x_px, y_px = transform.transform((point[0], point[1]))
    delta_x = x_px - event.x
    if mode == HOVER_MODE_X:
        return abs(delta_x)
    return (delta_x**2 + (y_px - event.y) ** 2) ** 0.5
