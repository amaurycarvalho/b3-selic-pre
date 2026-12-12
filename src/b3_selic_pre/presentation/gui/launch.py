"""Composition root da interface gráfica desktop."""

from __future__ import annotations

import logging
from pathlib import Path

from b3_selic_pre import __version__
from b3_selic_pre.application.tesouro import TesouroSeriesProvider
from b3_selic_pre.infrastructure.cached_client import CachedB3Client
from b3_selic_pre.infrastructure.calendar import build_calendar_services
from b3_selic_pre.infrastructure.desktop import (
    _icon_source,
    create_shortcut,
    shortcut_exists,
)
from b3_selic_pre.infrastructure.links import open_directory, open_url
from b3_selic_pre.infrastructure.logging_setup import configure_logging, log_dir
from b3_selic_pre.infrastructure.m2 import build_m2_services
from b3_selic_pre.infrastructure.market import build_market_services
from b3_selic_pre.infrastructure.release_check import fetch_latest_version
from b3_selic_pre.infrastructure.reserves import build_reserves_services
from b3_selic_pre.infrastructure.tesouro_btd import TesouroBtdClient
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_cached_client import (
    TesouroDiretoClient,
)
from b3_selic_pre.infrastructure.tesouro_series_cache import (
    TesouroSeriesCache,
)
from b3_selic_pre.presentation.gui.dependencies import GuiDependencies
from b3_selic_pre.presentation.gui.shell import AppShell as SelicPreApp
from b3_selic_pre.presentation.logging_utils import (
    install_exception_hooks,
    install_tk_exception_hook,
)
from b3_selic_pre.presentation.settings import Settings
from b3_selic_pre.presentation.tesouro_precompute import TesouroPrecompute


def _initial_date(service: object) -> str:
    from datetime import date

    reference = date.today().isoformat()
    resolution = service.resolve_business_day(reference)
    return resolution.data_resolvida


def launch_gui(
    settings: Settings | None = None,
    active_log: Path | None = None,
    *,
    configure: bool = True,
) -> None:
    """Inicia a janela principal montando os adapters de infraestrutura."""
    import tkinter as tk

    settings = settings or Settings()
    logger = logging.getLogger(__name__)
    if configure:
        active_log = configure_logging(
            retention_days=settings.log_retention_days()
        )
        install_exception_hooks(logger)
        if active_log is not None:
            logger.info(
                "Iniciando b3-selic-pre %s (GUI); log em %s",
                __version__,
                active_log,
            )
        else:
            logger.info("Iniciando b3-selic-pre %s (GUI)", __version__)
    root = tk.Tk()
    install_tk_exception_hook(root, logger)
    series_cache = TesouroSeriesCache()
    calendar = build_calendar_services()
    dependencies = GuiDependencies(
        client=CachedB3Client(calendar=calendar.service),
        shortcut_exists=shortcut_exists,
        create_shortcut=create_shortcut,
        icon_source=_icon_source,
        settings=settings,
        open_url=open_url,
        open_directory=open_directory,
        log_directory=lambda: str(log_dir()),
        latest_version=fetch_latest_version,
        tesouro_client=TesouroDiretoClient(
            cache=TesouroCache(calendar=calendar.service)
        ),
        tesouro_provider_factory=TesouroSeriesProvider,
        tesouro_series_cache=series_cache,
        tesouro_precompute=TesouroPrecompute(series_cache),
        tesouro_btd=TesouroBtdClient(),
        market_services=build_market_services(calendar=calendar.service),
        reserves_services=build_reserves_services(
            calendar=calendar.service
        ),
        m2_services=build_m2_services(calendar=calendar.service),
        calendar_service=calendar.service,
        holiday_cache=calendar.cache,
        initial_date=lambda: _initial_date(calendar.service),
    )
    app = SelicPreApp(root, dependencies)

    def on_closing() -> None:
        app._save_window_state()
        if getattr(app, "tesouro_tab", None) is not None:
            app.tesouro_tab.close()
        if getattr(app, "cambio_tab", None) is not None:
            app.cambio_tab.close()
        if getattr(app, "monetario_tab", None) is not None:
            app.monetario_tab.close()
        if getattr(app, "feriados_tab", None) is not None:
            app.feriados_tab.close()
        root.quit()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()
