"""Testes de guarda para as fronteiras da Clean Architecture.

As regras verificam o grafo real de imports em ``src/`` sem importar os
módulos (o que evita depender de Tk, matplotlib ou rede). Novas violações
falham imediatamente; exceções legítimas precisam ser adicionadas em
``tests/architecture_allowlist.py`` com justificativa explícita.
"""

import ast
import re
from pathlib import Path

from tests.architecture_allowlist import EXTERNAL_IMPORTS, LAYER_IMPORTS

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src" / "b3_selic_pre"

LAYERS = frozenset({"domain", "application", "infrastructure", "presentation"})

ALLOWED_LAYER_IMPORTS: dict[str, frozenset[str]] = {
    "domain": frozenset({"domain"}),
    "application": frozenset({"domain", "application"}),
    "infrastructure": frozenset({"domain", "application", "infrastructure"}),
    "presentation": frozenset({"domain", "application", "presentation"}),
}

FORBIDDEN_EXTERNAL_IMPORTS: dict[str, frozenset[str]] = {
    "domain": frozenset(
        {
            "base64",
            "csv",
            "http",
            "json",
            "matplotlib",
            "os",
            "pathlib",
            "PIL",
            "pyxclip",
            "requests",
            "shutil",
            "socket",
            "sqlite3",
            "subprocess",
            "tkinter",
            "urllib",
        }
    ),
    "application": frozenset(
        {
            "http",
            "matplotlib",
            "PIL",
            "pyxclip",
            "requests",
            "shutil",
            "socket",
            "sqlite3",
            "subprocess",
            "tkinter",
            "urllib",
        }
    ),
    "infrastructure": frozenset({"matplotlib", "PIL", "pyxclip", "tkinter"}),
}


def _python_files() -> list[Path]:
    return sorted(
        path
        for path in SRC.rglob("*.py")
        if "__pycache__" not in path.parts
    )


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(("b3_selic_pre", *parts))


def _layer_of(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) >= 2 and parts[1] in LAYERS:
        return parts[1]
    return None


def _imported_modules(tree: ast.AST) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module
        ):
            modules.add(node.module)
    return modules


def _imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module
        ):
            roots.add(node.module.split(".")[0])
    return roots


def _layer_violations() -> set[tuple[str, str]]:
    violations: set[tuple[str, str]] = set()
    for path in _python_files():
        importer = _module_name(path)
        own_layer = _layer_of(importer)
        if own_layer is None:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for imported in _imported_modules(tree):
            imported_layer = _layer_of(imported)
            if (
                imported_layer is not None
                and imported_layer not in ALLOWED_LAYER_IMPORTS[own_layer]
            ):
                violations.add((importer, imported_layer))
    return violations


def _external_violations() -> set[tuple[str, str]]:
    violations: set[tuple[str, str]] = set()
    for path in _python_files():
        importer = _module_name(path)
        own_layer = _layer_of(importer)
        if own_layer is None:
            continue
        forbidden = FORBIDDEN_EXTERNAL_IMPORTS.get(own_layer, frozenset())
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for root in _imported_roots(tree):
            if root in forbidden:
                violations.add((importer, root))
    return violations


def _format(violations: set[tuple[str, str]]) -> str:
    return "\n".join(
        f"  {importer} -> {imported}"
        for importer, imported in sorted(violations)
    )


DATABASE_MODULE = "b3_selic_pre.infrastructure.persistence.database"
PERSISTENCE_PREFIX = "b3_selic_pre.infrastructure.persistence."
MIGRATION_SQL_ALLOWLIST = frozenset(
    {"b3_selic_pre.infrastructure.persistence.migrations"}
)


def _module_files() -> list[tuple[str, Path]]:
    return [(_module_name(path), path) for path in _python_files()]


def _sqlite_connect_violations(
    entries: list[tuple[str, Path]],
) -> set[tuple[str, str]]:
    violations: set[tuple[str, str]] = set()
    for module, path in entries:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "connect"
                and isinstance(func.value, ast.Name)
                and func.value.id == "sqlite3"
                and module != DATABASE_MODULE
            ):
                violations.add((module, "sqlite3.connect"))
    return violations


def _extension_enable_violations(
    entries: list[tuple[str, Path]],
) -> set[tuple[str, str]]:
    violations: set[tuple[str, str]] = set()
    for module, path in entries:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr == "enable_load_extension"
            ):
                continue
            if _enables_extension(node):
                violations.add((module, "enable_load_extension(True)"))
    return violations


def _enables_extension(node: ast.Call) -> bool:
    if node.args:
        first = node.args[0]
        return isinstance(first, ast.Constant) and first.value is True
    for keyword in node.keywords:
        if (
            keyword.arg in ("enabled", "enable")
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
        ):
            return True
    return False


def _is_dynamic_sql(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return not isinstance(node.value, str)
    return True


def _dynamic_sql_violations(
    entries: list[tuple[str, Path]],
) -> set[tuple[str, str]]:
    violations: set[tuple[str, str]] = set()
    for module, path in entries:
        if not module.startswith(PERSISTENCE_PREFIX):
            continue
        if module in MIGRATION_SQL_ALLOWLIST:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr in ("execute", "executescript")
            ):
                continue
            if node.args and _is_dynamic_sql(node.args[0]):
                violations.add((module, "SQL dinâmico"))
    return violations


def _temp_entry(tmp_path: Path, module: str, source: str) -> tuple[str, Path]:
    path = tmp_path / f"{module.rsplit('.', 1)[-1]}.py"
    path.write_text(source, encoding="utf-8")
    return module, path


class TestLayerBoundaries:
    def test_layer_dependencies_follow_clean_architecture(self):
        unapproved = _layer_violations() - set(LAYER_IMPORTS)
        assert not unapproved, (
            "Violação de fronteira de camada detectada:\n"
            f"{_format(unapproved)}\n"
            "Corrija a dependência ou registre uma aprovação explícita em "
            "tests/architecture_allowlist.py."
        )

    def test_allowlisted_layer_exceptions_are_still_needed(self):
        stale = set(LAYER_IMPORTS) - _layer_violations()
        assert not stale, (
            "Aprovações de camada obsoletas (a violação não existe mais):\n"
            f"{_format(stale)}\n"
            "Remova a entrada de tests/architecture_allowlist.py."
        )


class TestInternalLayerPurity:
    def test_domain_has_no_io_or_framework_imports(self):
        violations = {
            item
            for item in _external_violations()
            if _layer_of(item[0]) == "domain"
        }
        unapproved = violations - set(EXTERNAL_IMPORTS)
        assert not unapproved, (
            "A camada domain deve ser pura (sem I/O, frameworks ou UI):\n"
            f"{_format(unapproved)}\n"
            "Mova a responsabilidade para infrastructure/application ou "
            "registre uma aprovação explícita."
        )

    def test_application_has_no_ui_or_network_imports(self):
        violations = {
            item
            for item in _external_violations()
            if _layer_of(item[0]) == "application"
        }
        assert not violations, (
            "A camada application deve ser headless (sem UI ou rede):\n"
            f"{_format(violations)}\n"
            "Injete a dependência a partir da presentation/infrastructure."
        )

    def test_infrastructure_has_no_ui_imports(self):
        violations = {
            item
            for item in _external_violations()
            if _layer_of(item[0]) == "infrastructure"
        }
        assert not violations, (
            "A camada infrastructure não deve depender de UI:\n"
            f"{_format(violations)}"
        )

    def test_allowlisted_external_exceptions_are_still_needed(self):
        stale = set(EXTERNAL_IMPORTS) - _external_violations()
        assert not stale, (
            "Aprovações externas obsoletas (a violação não existe mais):\n"
            f"{_format(stale)}\n"
            "Remova a entrada de tests/architecture_allowlist.py."
        )


class TestSqlitePersistenceGovernance:
    def test_sqlite3_connect_only_in_central_database_module(self):
        violations = _sqlite_connect_violations(_module_files())
        assert not violations, (
            "sqlite3.connect deve ser chamado apenas em persistence/database.py:\n"
            f"{_format(violations)}"
        )

    def test_sqlite3_connect_violation_is_detected(self, tmp_path):
        entry = _temp_entry(
            tmp_path,
            "b3_selic_pre.infrastructure.market.bad_repo",
            "import sqlite3\n\ndef open_db(path):\n"
            "    return sqlite3.connect(path)\n",
        )
        assert _sqlite_connect_violations([entry]) == {
            ("b3_selic_pre.infrastructure.market.bad_repo", "sqlite3.connect")
        }
        allowed = _temp_entry(
            tmp_path,
            DATABASE_MODULE,
            "import sqlite3\n\ndef open_db(path):\n"
            "    return sqlite3.connect(path)\n",
        )
        assert not _sqlite_connect_violations([allowed])

    def test_extension_enabling_is_forbidden(self):
        violations = _extension_enable_violations(_module_files())
        assert not violations, (
            "enable_load_extension(True) é proibido:\n"
            f"{_format(violations)}"
        )

    def test_extension_enable_violation_is_detected(self, tmp_path):
        entry = _temp_entry(
            tmp_path,
            "b3_selic_pre.infrastructure.persistence.bad",
            "def enable(connection):\n"
            "    connection.enable_load_extension(True)\n",
        )
        assert _extension_enable_violations([entry]) == {
            (
                "b3_selic_pre.infrastructure.persistence.bad",
                "enable_load_extension(True)",
            )
        }
        safe = _temp_entry(
            tmp_path,
            "b3_selic_pre.infrastructure.persistence.safe",
            "def disable(connection):\n"
            "    connection.enable_load_extension(False)\n",
        )
        assert not _extension_enable_violations([safe])

    def test_dynamic_sql_is_forbidden_in_persistence(self):
        violations = _dynamic_sql_violations(_module_files())
        assert not violations, (
            "SQL dinâmico é proibido na persistência fora de migrações:\n"
            f"{_format(violations)}"
        )

    def test_dynamic_sql_violation_is_detected_and_migration_allowed(
        self, tmp_path
    ):
        bad = _temp_entry(
            tmp_path,
            "b3_selic_pre.infrastructure.persistence.repositories.bad",
            "def query(connection, table):\n"
            "    return connection.execute(f'SELECT * FROM {table}')\n",
        )
        assert _dynamic_sql_violations([bad]) == {
            (
                "b3_selic_pre.infrastructure.persistence.repositories.bad",
                "SQL dinâmico",
            )
        }
        migration = _temp_entry(
            tmp_path,
            "b3_selic_pre.infrastructure.persistence.migrations",
            "def set_version(connection, version):\n"
            "    connection.execute(f'PRAGMA user_version = {version}')\n",
        )
        assert not _dynamic_sql_violations([migration])

    def test_application_does_not_import_sqlite3(self):
        violations = {
            item
            for item in _external_violations()
            if _layer_of(item[0]) == "application" and item[1] == "sqlite3"
        }
        assert not violations, (
            "A camada application não pode importar sqlite3:\n"
            f"{_format(violations)}"
        )

_SQL_LITERAL = re.compile(
    r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|"
    r"DELETE\s+FROM|CREATE\s+TABLE|DROP\s+TABLE)\b",
    re.IGNORECASE | re.DOTALL,
)


def _sql_literal_violations() -> set[str]:
    violations: set[str] = set()
    for module, path in _module_files():
        if _layer_of(module) not in ("domain", "application"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if _SQL_LITERAL.search(node.value):
                    violations.add(module)
                    break
    return violations


class TestNoSqlInPolicies:
    def test_application_and_domain_have_no_sql_literals(self):
        violations = _sql_literal_violations()
        assert not violations, (
            "SQL deve ficar em infrastructure/persistence: "
            f"{sorted(violations)}"
        )
