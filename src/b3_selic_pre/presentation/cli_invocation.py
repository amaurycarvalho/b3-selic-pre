"""Formatação dos metadados de invocação registrados pela CLI."""

from __future__ import annotations

import argparse
import shlex

from b3_selic_pre.presentation import cli_parser


def command_hint(argv: list[str]) -> str:
    """Return a short command label for logging before parsing."""
    if not argv:
        return "gui"
    first = argv[0]
    if first in cli_parser.SUBCOMMANDS:
        return first
    if first in ("--help", "-h"):
        return "help"
    if first == "--version":
        return "version"
    return "desconhecido"


def format_argv(argv: list[str]) -> str:
    """Return a shell-like representation of the raw argv."""
    return shlex.join(argv) if argv else "(nenhum)"


def format_args(args: argparse.Namespace) -> str:
    """Return sorted key=value pairs for the parsed namespace."""
    pairs = []
    for key, value in sorted(vars(args).items()):
        if key == "comando" or value is None or value is False:
            continue
        pairs.append(key if value is True else f"{key}={value}")
    return " ".join(pairs) if pairs else "(nenhum)"


__all__ = ["command_hint", "format_args", "format_argv"]
