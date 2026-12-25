"""Interface de linha de comando do b3-selic-pre."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from b3_selic_pre import __version__
from b3_selic_pre.infrastructure.action_lock import ActionLock
from b3_selic_pre.infrastructure.cached_client import CachedB3Client
from b3_selic_pre.infrastructure.desktop import create_shortcut
from b3_selic_pre.infrastructure.logging_setup import (
    LOG_ACTIVE_NAME,
    configure_logging,
    configure_stderr_logging,
    log_dir,
)
from b3_selic_pre.infrastructure.rates_factory import build_rates_services
from b3_selic_pre.infrastructure.tesouro_cache import (
    TesouroCache,
    default_tesouro_lock_path,
)
from b3_selic_pre.presentation import cli_commands, cli_diagnostics, cli_parser
from b3_selic_pre.presentation.cli_invocation import (
    command_hint,
    format_args,
    format_argv,
)
from b3_selic_pre.presentation.logging_utils import (
    execution_exit_code,
    install_exception_hooks,
    log_invocation,
)
from b3_selic_pre.presentation.settings import Settings

_SHORTCUT_MESSAGE = "Atalho criado em ~/Desktop/ e ~/.local/share/applications/"
_TESOURO_HANDLERS = {
    "tesouro": "tesouro",
    "tesouro-resgates": "tesouro_resgates",
    "tesouro-estoque": "tesouro_estoque",
}


def launch_gui(*args: object, **kwargs: object) -> None:
    """Importa e inicia a GUI apenas quando o modo gráfico é solicitado."""
    from b3_selic_pre.presentation.gui import launch_gui as _launch_gui

    _launch_gui(*args, **kwargs)


def _wait_message() -> None:
    print("Aguardando outra ação de dados...", file=sys.stderr)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Interpreta os argumentos da linha de comando e retorna as opções."""
    return cli_parser.parse_args(argv)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _exit_code(code: object) -> int:
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    return 1


def _log_startup(
    logger: logging.Logger, active_log: Path | None, mode: str
) -> None:
    if active_log is not None:
        logger.info(
            "Iniciando b3-selic-pre %s (%s); log em %s",
            __version__,
            mode,
            active_log,
        )
    else:
        logger.info("Iniciando b3-selic-pre %s (%s)", __version__, mode)


def _log_text(active_log: Path | None) -> str | None:
    path = active_log or (log_dir() / LOG_ACTIVE_NAME)
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _calendar_services() -> object:
    from b3_selic_pre.infrastructure.calendar import build_calendar_services

    return build_calendar_services()


def _run_mcp(args: argparse.Namespace, settings: Settings) -> int:
    from b3_selic_pre.infrastructure.m2 import build_m2_services
    from b3_selic_pre.infrastructure.market import build_market_services
    from b3_selic_pre.infrastructure.reserves import build_reserves_services
    from b3_selic_pre.infrastructure.tesouro_factory import (
        build_tesouro_services,
    )
    from b3_selic_pre.presentation.mcp.command import run_mcp_command

    calendar = _calendar_services()
    tesouro_services = build_tesouro_services(
        calendar=calendar.service
    )
    rates_services = build_rates_services(
        client_factory=CachedB3Client,
        calendar=calendar.service,
    )
    return run_mcp_command(
        args,
        settings,
        cache=rates_services.cache_reader,
        client_factory=lambda: rates_services.client,
        lock_factory=lambda: ActionLock(on_wait=_wait_message),
        tesouro_cache=TesouroCache(calendar=calendar.service),
        tesouro_cache_factory=lambda resource: TesouroCache(
            resource=resource, calendar=calendar.service
        ),
        tesouro_services=tesouro_services,
        market_services=build_market_services(calendar=calendar.service),
        reserves_services=build_reserves_services(calendar=calendar.service),
        m2_services=build_m2_services(calendar=calendar.service),
        calendar_services=calendar,
    )


def _dispatch_tesouro(
    args: argparse.Namespace, handler: object
) -> int:
    from b3_selic_pre.infrastructure.tesouro_factory import (
        build_tesouro_services,
    )

    try:
        with ActionLock(
            path=default_tesouro_lock_path(), on_wait=_wait_message
        ):
            services = build_tesouro_services()
            return handler(args, services.client)
    except TimeoutError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def _dispatch_mercado(args: argparse.Namespace) -> int:
    from b3_selic_pre.infrastructure.market import build_market_services
    from b3_selic_pre.presentation.market_tab import MarketTabController

    calendar = _calendar_services()
    return cli_commands.mercado(
        args,
        MarketTabController(
            build_market_services(calendar=calendar.service)
        ),
    )


def _dispatch_reservas(args: argparse.Namespace) -> int:
    from b3_selic_pre.infrastructure.reserves import build_reserves_services
    from b3_selic_pre.presentation.reserves_tab import ReservesTabController

    calendar = _calendar_services()
    return cli_commands.reservas(
        args,
        ReservesTabController(
            build_reserves_services(calendar=calendar.service)
        ),
    )


def _dispatch_m2(args: argparse.Namespace) -> int:
    from b3_selic_pre.infrastructure.m2 import build_m2_services
    services = build_m2_services(calendar=_calendar_services().service)
    return cli_commands.m2(args, cli_commands.m2_controller(services))


def _dispatch_feriados(args: argparse.Namespace) -> int:
    from b3_selic_pre.presentation.cli_feriados import feriados

    calendar = _calendar_services()
    return feriados(args, calendar.cache, calendar.service)


def _dispatch_curve(
    args: argparse.Namespace, settings: Settings, active_log: Path | None
) -> int | None:
    if args.comando not in ("consultar", "atualizar", "exportar"):
        return None
    calendar = _calendar_services()
    services = build_rates_services(
        client_factory=CachedB3Client,
        calendar=calendar.service,
    )
    client = services.client
    if args.comando == "consultar":
        return cli_commands.consultar(args, client, calendar.service)
    if args.comando == "atualizar":
        try:
            with ActionLock(on_wait=_wait_message):
                return cli_commands.atualizar(
                    args, settings, client, calendar.service
                )
        except TimeoutError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    log_content = _log_text(active_log) if args.log else None
    return cli_commands.exportar(
        args, settings, client, log_content, calendar.service
    )


def _dispatch_migration_audit(args: argparse.Namespace) -> int:
    import json

    from b3_selic_pre.infrastructure.persistence.database import Database
    from b3_selic_pre.infrastructure.persistence.migration_report import (
        build_migration_report,
    )
    from b3_selic_pre.infrastructure.persistence.verification_backfill import (
        backfill_verifications,
    )

    database = Database()
    if args.backfill_verificacao:
        backfill_verifications(
            database, cache_root=args.cache_dir
        )
    print(
        json.dumps(
            build_migration_report(database, cache_root=args.cache_dir),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _dispatch_legacy_cleanup(args: argparse.Namespace) -> int:
    import json

    from b3_selic_pre.infrastructure.persistence.database import Database
    from b3_selic_pre.infrastructure.persistence.legacy_artifacts import (
        housekeeping_legacy_artifacts,
    )

    result = housekeeping_legacy_artifacts(
        args.cache_dir,
        database=Database(),
        dry_run=not args.executar,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _dispatch_maintenance(args: argparse.Namespace) -> int | None:
    if args.comando in ("diagnostico", "diagnostico-sqlite"):
        from b3_selic_pre.infrastructure.persistence.diagnostics import (
            build_diagnostics,
        )

        return cli_diagnostics.diagnostico(build_diagnostics)
    if args.comando == "auditoria-migracao":
        return _dispatch_migration_audit(args)
    if args.comando == "limpeza-legado":
        return _dispatch_legacy_cleanup(args)
    return None


def _dispatch_other(
    args: argparse.Namespace, settings: Settings, active_log: Path | None
) -> int | None:
    maintenance = _dispatch_maintenance(args)
    if maintenance is not None:
        return maintenance
    if args.comando in _TESOURO_HANDLERS:
        handler = getattr(cli_commands, _TESOURO_HANDLERS[args.comando])
        return _dispatch_tesouro(args, handler)
    if args.comando == "mercado":
        return _dispatch_mercado(args)
    if args.comando == "reservas":
        return _dispatch_reservas(args)
    if args.comando == "m2":
        return _dispatch_m2(args)
    if args.comando == "feriados":
        return _dispatch_feriados(args)
    if args.comando == "mcp":
        return _run_mcp(args, settings)
    if args.comando == "criar-atalho":
        create_shortcut()
        print(_SHORTCUT_MESSAGE)
        return 0
    if args.comando == "gui":
        launch_gui(settings=settings, active_log=active_log, configure=False)
        return 0
    return None


def _dispatch(
    args: argparse.Namespace, settings: Settings, active_log: Path | None
) -> int:
    for dispatcher in (_dispatch_curve, _dispatch_other):
        code = dispatcher(args, settings, active_log)
        if code is not None:
            return code
    print("Informe um subcomando. Use --help para ver as opções.", file=sys.stderr)
    return 2



def _configure_logging_mode(
    argv: list[str], settings: Settings
) -> Path | None:
    """Configure file logging or stderr-only logging for MCP."""
    # MCP must not create or write the active file log while serving.
    if argv and argv[0] == "mcp":
        configure_stderr_logging()
        return None
    return configure_logging(
        retention_days=settings.log_retention_days()
    )


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da CLI: despacha subcomandos e registra a invocação."""
    if argv is None:
        argv = sys.argv[1:]
    settings = Settings()
    # The MCP command has its own logging contract; all others share the file log.
    active_log = _configure_logging_mode(argv, settings)
    logger = logging.getLogger(__name__)
    install_exception_hooks(logger)
    mode = "GUI" if not argv or argv[0] == "gui" else "CLI"
    _log_startup(logger, active_log, mode)
    inicio = _now_iso()
    started = time.monotonic()
    comando = command_hint(argv)
    argumentos = format_argv(argv)
    codigo = 0
    try:
        if not argv:
            launch_gui(
                settings=settings,
                active_log=active_log,
                configure=False,
            )
            return 0
        args = parse_args(argv)
        comando = args.comando or "gui"
        argumentos = format_args(args)
        codigo = _dispatch(args, settings, active_log)
        return codigo
    except SystemExit as exc:
        codigo = _exit_code(exc.code)
        return codigo
    except Exception as exc:
        codigo = 1
        code = execution_exit_code(logger, exc)
        if code is not None:
            return code
        raise
    finally:
        log_invocation(
            logger,
            comando,
            argumentos,
            inicio,
            _now_iso(),
            time.monotonic() - started,
            codigo,
        )
