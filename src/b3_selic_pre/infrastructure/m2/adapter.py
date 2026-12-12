"""Adaptador BCB SGS das séries do agregado monetário M2."""

from __future__ import annotations

import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime

from b3_selic_pre.application.m2.parsing import parse_m2_sgs
from b3_selic_pre.domain.m2 import FONTE_M2_PRIMARIA
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.infrastructure.market.bcb_client import BcbSgsClient

CODIGO_M2_PRIMARIA = 27810
CODIGO_M2_FALLBACK = 27842


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class BcbM2Client(BcbSgsClient):
    """Fetch one official M2 series from BCB SGS with provenance."""

    def __init__(
        self: BcbM2Client,
        opener: Callable[..., object] | None = None,
        timeout: int = 30,
        sleep: Callable[[float], object] = time.sleep,
        codigo: int = CODIGO_M2_PRIMARIA,
        fonte: str = FONTE_M2_PRIMARIA,
    ) -> None:
        """Initialize the M2 client with timeout and transient retry."""
        super().__init__(
            opener=opener or urllib.request.urlopen,
            timeout=timeout,
            sleep=sleep,
            codigo=codigo,
        )
        self.fonte = fonte

    def fetch_series(
        self: BcbM2Client, inicio: str, fim: str
    ) -> list[MarketQuote]:
        """Fetch M2 points in thousands of reais between two ISO dates."""
        return parse_m2_sgs(
            self.fetch_payload(inicio, fim),
            source=self.fonte,
            extraido_em=_now_iso(),
        )


__all__ = [
    "CODIGO_M2_FALLBACK",
    "CODIGO_M2_PRIMARIA",
    "BcbM2Client",
]
