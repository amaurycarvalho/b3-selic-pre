"""Informações institucionais e comparação de versões do diálogo Sobre."""

from __future__ import annotations

from dataclasses import dataclass

APP_NAME = "Taxas Referenciais SELIC (B3)"
LICENSE_TEXT = "Software livre e de código aberto (GNU GPLv3)"
DESCRIPTION = (
    "Aplicativo para acompanhar juros, Tesouro Direto, dólar, ouro, reservas "
    "internacionais, M2 e feriados no Brasil."
)
REPOSITORY_URL = "https://github.com/amaurycarvalho/b3-selic-pre"
RELEASES_URL = f"{REPOSITORY_URL}/releases"
FEATURES_TITLE = "Funcionalidades"
FEATURES_SUMMARY = (
    (
        "Interface gráfica em abas para consultar SELIC Pré, Tesouro Direto, "
        "Dólar e Ouro (Câmbio e Reserva), Reservas Internacionais, Monetário "
        "(M2), Feriados e Sobre."
    ),
    (
        "Curva SELIC Pré da B3 com gráficos de curva, evolução histórica com "
        "janela (30 dias a Tudo) e amostragem (Semanal, Fibonacci, Quinzenal, "
        "Mensal, Aleatório e Mediana) sobre o cache, visão 3D, análise automática "
        "em linguagem simples, cópia e exportação."
    ),
    (
        "Tesouro Direto com vendas, recompras, cupons, vencimentos, estoque e "
        "apetite do mercado por família de título, incluindo gráficos de "
        "participação e evolução."
    ),
    (
        "Dólar e ouro com histórico de 12 meses, cenário estatístico, base "
        "100, retrações de Fibonacci e sinais de política cambial."
    ),
    (
        "Reservas Internacionais do Brasil com série diária do BCB, janelas de "
        "12 meses ou 3 anos, indicadores de tendência e aviso de defasagem."
    ),
    (
        "Agregado monetário M2 do BCB com janelas de 6 meses a 10 anos, base "
        "100 e indicadores de crescimento."
    ),
    (
        "Calendário de feriados nacionais da ANBIMA para verificar dias úteis "
        "e explicar ajustes de data."
    ),
    (
        "Linha de comando para consultar, atualizar e exportar todos os dados, "
        "além de criar atalho no desktop."
    ),
    (
        "Servidor MCP somente leitura para agentes de IA e outras ferramentas "
        "externas usarem o cache local."
    ),
    (
        "Cache local em disco, registro de logs, exportação em CSV/JSON e "
        "carregamento em segundo plano para o aplicativo abrir rapidamente."
    ),
)

_VERSION_SEGMENTS = 3


def features_text() -> str:
    """Return the shared feature summary formatted as Markdown bullets."""
    return "\n".join(f"- {item}" for item in FEATURES_SUMMARY)


@dataclass(frozen=True)
class AboutInfo:
    """Dados exibidos na janela de informações da aplicação."""

    name: str
    version: str
    release_date: str
    license_text: str
    description: str
    repository_url: str

    @property
    def title(self: AboutInfo) -> str:
        """Return the application name and version shown as the heading."""
        return f"{self.name} v{self.version}"


def build_about_info(version: str, release_date: str) -> AboutInfo:
    """Build the dialog metadata from the package version and release date."""
    return AboutInfo(
        name=APP_NAME,
        version=version,
        release_date=release_date,
        license_text=LICENSE_TEXT,
        description=DESCRIPTION,
        repository_url=REPOSITORY_URL,
    )


def normalize_version(value: str | None) -> str | None:
    """Normalize a version to ``X.Y.Z`` without a ``v`` prefix."""
    if value is None:
        return None
    text = value.strip()
    if text[:1] in {"v", "V"}:
        text = text[1:]
    parts = text.split(".")
    if not parts or len(parts) > _VERSION_SEGMENTS:
        return None
    if any(not part.isdigit() for part in parts):
        return None
    numbers = [int(part) for part in parts]
    numbers.extend([0] * (_VERSION_SEGMENTS - len(numbers)))
    return ".".join(str(number) for number in numbers)


def _version_key(value: str | None) -> tuple[int, int, int] | None:
    normalized = normalize_version(value)
    if normalized is None:
        return None
    first, second, third = normalized.split(".")
    return int(first), int(second), int(third)


def is_newer_version(current: str | None, candidate: str | None) -> bool:
    """Return whether ``candidate`` is a valid version newer than ``current``."""
    current_key = _version_key(current)
    candidate_key = _version_key(candidate)
    if current_key is None or candidate_key is None:
        return False
    return candidate_key > current_key


def new_version_notice(
    current_version: str | None,
    latest_version: str | None,
) -> str | None:
    """Return the update notice when a newer valid version is available."""
    latest = normalize_version(latest_version)
    if latest is None or not is_newer_version(current_version, latest):
        return None
    return f"Nova versão v{latest} disponível"


def release_page_url(version: str | None) -> str:
    """Return the release page URL for a version, falling back to releases."""
    normalized = normalize_version(version)
    if normalized is None:
        return f"{RELEASES_URL}/latest"
    return f"{RELEASES_URL}/tag/v{normalized}"
