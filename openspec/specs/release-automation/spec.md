## Purpose

Automatizar a versão da aplicação, o changelog, a tag e a publicação de executáveis do `b3-selic-pre` a partir dos commits convencionais integrados em `main`, sem push direto e mantendo histórico de release em branches dedicadas.

## Requirements

### Requirement: Versionamento automático por Conventional Commits

O workflow de release SHALL derivar a próxima versão semântica dos commits convencionais existentes em `main` desde a última tag `v*`.

- `BREAKING CHANGE` ou `!` SHALL incrementar a versão major.
- `feat` SHALL incrementar a versão minor quando não houver breaking change.
- Demais tipos convencionais SHALL incrementar a versão patch.
- Commits de merge e commits `chore(release): vX.Y.Z` SHALL ser ignorados no cálculo.
- Commits não convencionais SHALL bloquear a automação com erro explícito.

#### Scenario: Feature gera versão minor

- **WHEN** a última tag é `v1.2.0` e existe um commit `feat: nova aba` em `main`
- **THEN** a próxima versão SHALL ser `1.3.0`

#### Scenario: Breaking change gera versão major

- **WHEN** a última tag é `v1.2.0` e existe um commit com `BREAKING CHANGE:`
- **THEN** a próxima versão SHALL ser `2.0.0`

#### Scenario: Correção gera versão patch

- **WHEN** a última tag é `v1.2.0` e existe apenas um commit `fix: corrige carga`
- **THEN** a próxima versão SHALL ser `1.2.1`

### Requirement: Release PR automática

Após um push em `main` que não seja um commit de release, o workflow SHALL criar ou atualizar uma pull request de release estável na branch `chore/release`, contendo a atualização de versão, a data de release e o `CHANGELOG.md`.

- A PR SHALL ter título `chore(release): vX.Y.Z`.
- A PR SHALL ser atualizada quando novos commits forem integrados em `main`.
- A PR SHALL ser integrada por Squash and Merge, nunca por push direto.
- O secret `RELEASE_TOKEN` SHALL ser obrigatório para criar a PR de release e habilitar auto-merge.
- Sem `RELEASE_TOKEN`, o workflow SHALL falhar com mensagem explícita antes de criar a PR.

#### Scenario: Primeira PR de release

- **WHEN** um commit convencional é integrado em `main` sem tag para a próxima versão
- **THEN** o workflow cria `chore/release` com a versão e o changelog atualizados
- **THEN** o workflow abre uma PR para `main` com o título `chore(release): vX.Y.Z`

#### Scenario: PR de release atualizada

- **WHEN** novos commits chegam em `main` enquanto a PR de release está aberta
- **THEN** o workflow atualiza a branch `chore/release` e o corpo da PR com a nova versão e o changelog

### Requirement: Release automática após merge da PR

Quando o commit de release chega em `main`, o workflow SHALL executar o quality gate, construir os binários multiplataforma, criar a tag anotada `vX.Y.Z`, criar ou atualizar a branch `release/vX.Y.Z` no commit tagueado e publicar a GitHub Release.

- A tag SHALL apontar para o commit de release em `main`.
- A branch `release/vX.Y.Z` SHALL ser o histórico imutável daquela release.
- A GitHub Release SHALL conter os binários de Linux, Windows e macOS e o arquivo `b3-selic-pre.desktop`.
- O corpo da GitHub Release SHALL ser extraído da seção correspondente do `CHANGELOG.md`.
- O workflow SHALL ser idempotente: se a tag já existir, não deve republicar a release.

#### Scenario: Publicação após merge

- **WHEN** o commit `chore(release): v1.3.0` está em `main` e a tag `v1.3.0` não existe
- **THEN** o workflow executa o quality gate e o build
- **THEN** cria a tag `v1.3.0` e a branch `release/v1.3.0`
- **THEN** publica a GitHub Release com os binários e as notas do changelog

#### Scenario: Reexecução idempotente

- **WHEN** o workflow é reexecutado e a tag `v1.3.0` já existe
- **THEN** nenhum build ou publicação é executado

### Requirement: Keep a Changelog gerado automaticamente

O `CHANGELOG.md` SHALL seguir o formato Keep a Changelog e SHALL ser atualizado automaticamente pela automação de release.

- A seção da versão SHALL usar o cabeçalho `## [X.Y.Z] - YYYY-MM-DD`.
- Os commits SHALL ser agrupados em `Added`, `Changed`, `Fixed`, `Deprecated`, `Removed` e `Security`.
- A seção `## [Unreleased]` SHALL ser preservada.
- Os links de comparação `[Unreleased]` e `[X.Y.Z]` SHALL ser atualizados.

#### Scenario: Changelog gerado a partir de commits

- **WHEN** a próxima versão é `1.3.0` e existem commits `feat` e `fix`
- **THEN** o `CHANGELOG.md` recebe `## [1.3.0] - YYYY-MM-DD`
- **THEN** a feature aparece em `### Added` e a correção em `### Fixed`

### Requirement: Histórico linear e sem push direto

O repositório SHALL aceitar alterações em `main` somente por pull request integrada com Squash and Merge.

- `main` SHALL ter histórico linear.
- Merge commits, rebase merge e push direto em `main` SHALL ser bloqueados pela proteção de branch/ruleset.
- Toda alteração SHALL partir de uma branch e ser integrada por PR.
- A branch de release de histórico SHALL ser `release/vX.Y.Z`.

#### Scenario: Push direto bloqueado

- **WHEN** alguém tenta fazer push direto em `main`
- **THEN** o repositório rejeita a atualização

#### Scenario: Squash and Merge

- **WHEN** uma PR é integrada
- **THEN** apenas o método Squash and Merge é permitido
- **THEN** um único commit convencional é criado em `main`

### Requirement: Remoção do fluxo manual de release

As skills manuais de versão, changelog e push de release SHALL ser removidas. A versão, o changelog, a tag e a release SHALL ser alterados somente pela automação.

#### Scenario: Skills manuais ausentes

- **WHEN** o repositório é inspecionado
- **THEN** não existem skills `release-version`, `release-push` ou `changelog`
- **THEN** a automação em `scripts/release_automation.py` é a fonte do fluxo de release

### Requirement: Disparo do workflow de release

O workflow de release SHALL ser disparado por push em `main` e por `workflow_dispatch` em `main`.

#### Scenario: Disparo automático

- **WHEN** uma PR é integrada em `main`
- **THEN** o workflow de release é iniciado

#### Scenario: Disparo manual

- **WHEN** um usuário executa o workflow manualmente em `main`
- **THEN** o workflow executa a mesma lógica automática
