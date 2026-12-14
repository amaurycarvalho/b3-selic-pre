## MODIFIED Requirements

### Requirement: PyInstaller spec references new entry point

The `b3-selic-pre.spec` file SHALL be updated so that `Analysis` points to `src/b3_selic_pre/__main__.py`, `datas` includes the icon from the new location, and the macOS `BUNDLE` version fields (`CFBundleShortVersionString` and `CFBundleVersion`) are derived from `b3_selic_pre.__version__` instead of duplicated literal versions.

#### Scenario: PyInstaller compiles the frozen binary

- **WHEN** running `pyinstaller b3-selic-pre.spec`
- **THEN** the resulting binary SHALL execute the same application with identical behavior to the pre-refactor build

#### Scenario: Bundle version follows package version

- **WHEN** `make build` gera o aplicativo macOS após uma atualização de `__version__` pelo release-please
- **THEN** os campos de versão do `BUNDLE` no spec refletem o valor de `b3_selic_pre.__version__`
- **THEN** não existe versão literal duplicada no `b3-selic-pre.spec`

### Requirement: All consumers are updated

Makefile, GitHub Actions workflows (`ci.yml`, `release-please.yml`, `release-build.yml`), README.md, `.gitignore`, `release-please-config.json`, `.release-please-manifest.json` and `scripts/check_commit_message.py` SHALL reflect the new package structure, release-please flow and build process. Manual release skills and `scripts/release_automation.py` SHALL NOT exist.

#### Scenario: `make test` passes

- **WHEN** running `make test`
- **THEN** all unit tests SHALL pass with no import errors

#### Scenario: `make build` produces binary

- **WHEN** running `make build`
- **THEN** a frozen binary SHALL exist at `dist/b3-selic-pre`

#### Scenario: CI test workflow passes

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** o workflow de CI executa `commit-lint` e `quality-gate` e conclui com sucesso

#### Scenario: CI release workflow builds all platforms

- **WHEN** uma GitHub Release `vX.Y.Z` é publicada pelo release-please
- **THEN** binários para Linux, Windows e macOS SHALL ser produzidos e anexados à release `vX.Y.Z` via `gh release upload`

#### Scenario: Fluxo de release antigo ausente

- **WHEN** o repositório é inspecionado após a migração
- **THEN** `scripts/release_automation.py` e o workflow antigo `release.yml` não existem
- **THEN** `release-please-config.json` e `.release-please-manifest.json` existem na raiz
