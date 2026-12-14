## Purpose

Automatizar a versão da aplicação, o changelog, a tag e a publicação de executáveis do `b3-selic-pre` a partir dos commits convencionais integrados em `main`, sem push direto e mantendo histórico de release em branches dedicadas.

## Requirements

### Requirement: Versionamento automático por Conventional Commits

O release-please SHALL derivar a próxima versão semântica dos commits convencionais existentes em `main` desde a última release/tag `v*`, usando o versionamento padrão: breaking change incrementa major, `feat` incrementa minor sem breaking change e `fix` incrementa patch. Commits `docs`, `chore`, `ci`, `test`, `refactor`, `build` e `style` SHALL NOT gerar release por si sós. A configuração SHALL usar `release-type: python` e manifesto iniciado em `1.4.0`.

#### Scenario: Feature gera versão minor

- **WHEN** a última release é `v1.2.0` e existe um commit `feat: nova aba` em `main`
- **THEN** a próxima versão proposta pelo release-please SHALL ser `1.3.0`

#### Scenario: Breaking change gera versão major

- **WHEN** a última release é `v1.2.0` e existe um commit com `BREAKING CHANGE:`
- **THEN** a próxima versão proposta SHALL ser `2.0.0`

#### Scenario: Correção gera versão patch

- **WHEN** a última release é `v1.2.0` e existe apenas um commit `fix: corrige carga`
- **THEN** a próxima versão proposta SHALL ser `1.2.1`

#### Scenario: Commits não liberáveis não geram release

- **WHEN** `main` contém apenas commits `docs:`, `chore:`, `ci:`, `test:`, `refactor:` ou `build:` desde a última release
- **THEN** o release-please não cria PR de release

### Requirement: Release PR automática

Após push em `main` ou `workflow_dispatch` em `main`, o release-please SHALL criar ou atualizar uma PR de release contra `main` usando o GitHub App, com título/corpo padrão, label `autorelease: pending`, versão, `CHANGELOG.md` e rodapé `Assisted-by: release-please`. A PR SHALL ser integrada por Squash and Merge manualmente pelo mantenedor; auto-merge SHALL NOT ser habilitado e não há aprovação humana obrigatória no ruleset por haver um único mantenedor.

#### Scenario: Primeira PR de release

- **WHEN** um commit `feat:` é integrado em `main` sem release para a próxima versão
- **THEN** o release-please cria ou atualiza a branch de release e abre uma PR para `main`
- **THEN** a PR contém a versão e o changelog atualizados no formato padrão

#### Scenario: PR de release atualizada

- **WHEN** novos commits liberáveis chegam em `main` enquanto a PR de release está aberta
- **THEN** o release-please atualiza a PR existente com a nova versão e o changelog

#### Scenario: Rodapé credita o release-please

- **WHEN** a PR de release é inspecionada
- **THEN** o corpo da PR contém o trailer `Assisted-by: release-please`

#### Scenario: PR de release não faz auto-merge

- **WHEN** a PR de release é criada ou atualizada
- **THEN** nenhum passo do workflow habilita auto-merge ou executa merge automático

### Requirement: Release automática após merge da PR

Quando a PR de release é integrada em `main`, o release-please SHALL criar a tag `vX.Y.Z` e publicar a GitHub Release com as notas geradas. A tag SHALL apontar para o commit de merge em `main`. Um workflow separado, disparado por `release: published`, SHALL construir os binários de Linux, Windows e macOS e anexá-los com `gh release upload`, incluindo `b3-selic-pre.desktop`. A branch `release/vX.Y.Z` SHALL NOT ser criada.

#### Scenario: Publicação após merge

- **WHEN** a PR de release de `v1.3.0` é integrada em `main`
- **THEN** o release-please cria a tag `v1.3.0` e a GitHub Release com as notas do changelog
- **THEN** o workflow de build é disparado pela release publicada

#### Scenario: Binários anexados à release

- **WHEN** o workflow de build conclui os builds de Linux, Windows e macOS
- **THEN** os binários e `b3-selic-pre.desktop` são anexados à GitHub Release via `gh release upload`

#### Scenario: Reexecução idempotente

- **WHEN** o workflow de build/upload é reexecutado ou acionado manualmente para uma tag `vX.Y.Z` já publicada
- **THEN** os assets são atualizados ou reenviados via `gh release upload` sem duplicar a tag ou a GitHub Release

#### Scenario: Sem branch histórica por release

- **WHEN** uma release é publicada
- **THEN** nenhuma branch `release/vX.Y.Z` é criada ou atualizada

### Requirement: Keep a Changelog gerado automaticamente

O `CHANGELOG.md` SHALL ser mantido pelo release-please no formato padrão da ferramenta, com seções padrão como `Features`, `Bug Fixes`, `Performance Improvements`, `Dependencies`, `Reverts` e `Documentation`, geradas a partir dos commits convencionais. Tipos não relevantes ficam ocultos. Quando o formato anterior ao release-please não for compatível, o histórico existente SHALL ser preservado em `CHANGELOG-ARCHIVE.md`.

#### Scenario: Changelog gerado a partir de commits

- **WHEN** a próxima versão é `1.3.0` e existem commits `feat` e `fix`
- **THEN** o `CHANGELOG.md` recebe uma seção de `1.3.0` no formato do release-please
- **THEN** a feature aparece em `Features` e a correção em `Bug Fixes`

#### Scenario: Tipos não relevantes ficam ocultos

- **WHEN** a release contém commits `chore`, `ci` ou `test`
- **THEN** esses commits não aparecem no changelog gerado pelo release-please

#### Scenario: Histórico anterior preservado

- **WHEN** o `CHANGELOG.md` legado é migrado para o formato do release-please
- **THEN** as entradas históricas permanecem disponíveis em `CHANGELOG-ARCHIVE.md`

### Requirement: Histórico linear e sem push direto

O repositório SHALL aceitar alterações em `main` somente por pull request integrada com Squash and Merge.

- `main` SHALL ter histórico linear.
- Merge commits, rebase merge e push direto em `main` SHALL ser bloqueados pela proteção de branch/ruleset.
- Toda alteração SHALL partir de uma branch e ser integrada por PR.
- O merge da PR de release SHALL ser manual, executado pelo mantenedor; auto-merge SHALL NOT ser usado.

#### Scenario: Push direto bloqueado

- **WHEN** alguém tenta fazer push direto em `main`
- **THEN** o repositório rejeita a atualização

#### Scenario: Squash and Merge

- **WHEN** uma PR é integrada
- **THEN** apenas o método Squash and Merge é permitido
- **THEN** um único commit convencional é criado em `main`

### Requirement: Remoção do fluxo manual de release

As skills manuais de versão, changelog e push de release SHALL NOT existir. A versão, o changelog, a tag e a release SHALL ser alterados somente pela automação do release-please configurada em `release-please-config.json`, `.release-please-manifest.json` e `.github/workflows/release-please.yml`. `scripts/release_automation.py`, seu teste e o workflow antigo `release.yml` SHALL ser removidos.

#### Scenario: Skills manuais ausentes

- **WHEN** o repositório é inspecionado
- **THEN** não existem skills `release-version`, `release-push` ou `changelog`
- **THEN** `scripts/release_automation.py` não existe mais

#### Scenario: Workflow antigo removido

- **WHEN** os workflows do repositório são inspecionados
- **THEN** o workflow antigo `release.yml` não existe
- **THEN** o fluxo de release usa `release-please-action` e um workflow separado de build/upload

### Requirement: Disparo do workflow de release

O workflow de release-please SHALL ser disparado por push em `main` e por `workflow_dispatch` em `main`. O workflow de build/upload SHALL ser disparado por `release: published` e por `workflow_dispatch` para recuperação manual.

#### Scenario: Disparo automático

- **WHEN** uma PR é integrada em `main`
- **THEN** o workflow de release-please é iniciado

#### Scenario: Disparo manual

- **WHEN** um usuário executa o workflow manualmente em `main`
- **THEN** o workflow de release-please executa a mesma lógica automática

#### Scenario: Disparo automático do build

- **WHEN** uma GitHub Release é publicada pelo release-please
- **THEN** o workflow de build/upload é iniciado para a tag publicada

### Requirement: Configuração mínima do release-please e rodapé de PR

O repositório SHALL manter `release-please-config.json` com `release-type: python`, pacote raiz `.` com `package-name: b3-selic-pre`, `include-component-in-tag: false` e `.release-please-manifest.json` com a versão corrente. A configuração SHALL permanecer mínima e o `pull-request-footer` SHALL creditar `Assisted-by: release-please`.

#### Scenario: Tag mantém o formato vX.Y.Z

- **WHEN** o release-please cria a tag da próxima versão
- **THEN** a tag criada é `vX.Y.Z`, sem prefixo de componente

#### Scenario: Rodapé compatível com a política de trailers

- **WHEN** o título e o corpo da PR de release são validados pelo commit-lint
- **THEN** o trailer `Assisted-by: release-please` é aceito pela validação

### Requirement: Atualização de __release_date__ pelo updater de arquivo extra

O campo `__release_date__` em `src/b3_selic_pre/__init__.py` SHALL ser atualizado na PR de release pelo updater genérico de `extra-files` do release-please, por meio da anotação `x-release-please-date` no formato `YYYY-MM-DD`, sem plugin externo.

#### Scenario: Data de release atualizada junto com a versão

- **WHEN** o release-please prepara uma PR de release com nova versão
- **THEN** `__version__` recebe a nova versão e `__release_date__` recebe a data no formato `YYYY-MM-DD`
- **THEN** a anotação `x-release-please-date` permanece na linha de `__release_date__`

#### Scenario: Data exibida pela aplicação

- **WHEN** o diálogo About da aplicação lê `b3_selic_pre.__release_date__`
- **THEN** o valor corresponde à data atualizada na última PR de release
