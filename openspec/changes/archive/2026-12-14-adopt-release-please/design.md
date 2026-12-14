# Design

## Context

Ver `proposal.md` - Why. O repositorio atual usa um script Python proprio (`scripts/release_automation.py`) e dois workflows (`ci.yml` e `release.yml`) para derivar versao de tags/HEAD, abrir a PR `chore/release`, habilitar auto-merge, criar tag/branch historica `release/vX.Y.Z` e publicar binarios. A migracao troca essa logica pelo `googleapis/release-please-action` e mantem no repositorio apenas o quality gate e o build/upload de binarios.

Restricoes relevantes:

- o repositorio usa Squash and Merge e historico linear em `main`;
- o projeto e Python com `src/` layout e versao em `pyproject.toml` e `src/b3_selic_pre/__init__.py`;
- `__release_date__` e exibido no dialogo About e deve continuar atualizando;
- a politica de trailers exige `Assisted-by:` para automacao/agentes;
- a `main` deve continuar protegida por checks obrigatorios, merge manual e sem bypass; como o repositorio tem um unico mantenedor humano, nao havera aprovacao humana/code owner obrigatoria no ruleset (decisao registrada);
- as actions devem ser fixadas por SHA e o fluxo nao pode mais depender de PAT.

## Goals / Non-Goals

**Goals:**

- usar o release-please padrao para versionamento, changelog, PR de release, tag `vX.Y.Z` e GitHub Release;
- manter customizacao restrita a configuracao minima: `release-type: python`, `include-component-in-tag: false`, updater de `__release_date__` e `pull-request-footer`;
- eliminar PAT, force-push, auto-merge, branch `chore/release` e branch historica `release/vX.Y.Z`;
- manter build multiplataforma e publicacao de assets usando `gh release upload`;
- endurecer o pipeline com GitHub App, SHA pinning, menor privilegio, mascaramento de logs e rulesets sem bypass.

**Non-Goals:**

- suportar monorepo ou multiplos componentes;
- customizar secoes do changelog ou o formato de titulo do release-please;
- manter `scripts/release_automation.py` ou compatibilidade com o fluxo antigo;
- apagar tags/GitHub Releases historicas existentes;
- criar uma etapa de release draft ou aprovacao manual adicional no environment (salvo decisao futura).

## Decisions

### 1. Configuracao minima do release-please

Criar `release-please-config.json` com estrategia `python`, pacote raiz `.` e `include-component-in-tag: false`, e `.release-please-manifest.json` com `{".": "1.4.0"}`. Nao configurar `changelog-sections`, `pull-request-title-pattern` ou `versioning-strategy`; usar os padroes do release-please.

**Por que:** atende ao pedido de adocao na integra com minimo de personalizacao e preserva tags `vX.Y.Z` e o formato atual do projeto.

**Alternativas:** usar `release-type` direto no input da action sem manifest (menos arquivos, mas menos explicito e sem o formato recomendado de configuracao); adotar `semantic-release` ou automacao propria (mais codigo e/ou conflito com o padrao escolhido).

### 2. Changelog e migracao do historico

O release-please passa a ser dono do `CHANGELOG.md` no formato padrao (`Features`, `Bug Fixes`, `Performance Improvements`, `Dependencies`, `Reverts`, `Documentation`, com tipos irrelevantes ocultos). Se o `CHANGELOG.md` atual nao for compativel com o updater, preservar o historico em `CHANGELOG-ARCHIVE.md` e iniciar o `CHANGELOG.md` no formato padrao.

**Por que:** evita manter dois formatos e aceita o comportamento padrao da ferramenta.

### 3. Updater de `__release_date__` sem plugin externo

Adicionar a anotacao `# x-release-please-date` na linha de `__release_date__` em `src/b3_selic_pre/__init__.py` e declarar em `release-please-config.json`:

```json
"extra-files": [
  { "type": "generic", "path": "src/b3_selic_pre/__init__.py" }
]
```

O updater `generic` nativo do release-please reconhece `x-release-please-date` e substitui a data no formato `YYYY-MM-DD` na mesma PR de release. O release-please combina updates do mesmo arquivo (`mergeUpdates`), preservando a atualizacao de `__version__` feita pela estrategia Python.

**Por que:** atende ao requisito de manter `__release_date__` sem criar um plugin/updater JavaScript mantido pelo repositorio.

**Alternativas:** criar um plugin/updater customizado em JS (mais codigo e mais uma dependencia de manutencao); remover `__release_date__` (rejeitado pelo usuario); atualizar a data por pos-processamento no workflow (criaria commit/PR adicional fora do release-please).

### 4. Rodape da PR de release e compatibilidade com commit-lint

Configurar `pull-request-footer` para terminar com o trailer:

```text
This PR was generated with Release Please.

Assisted-by: release-please
```

Ajustar `scripts/conventional_commits.py`/`scripts/check_commit_message.py` para reconhecer como release o titulo/commit padrao do release-please (ex.: `chore(main): release b3-selic-pre vX.Y.Z`), mantendo a excecao do `Co-authored-by` do `github-actions[bot]` apenas para commits de release. O titulo padrao do release-please nao sera sobrescrito por `pull-request-title-pattern`.

**Por que:** preserva a politica de credito e a validacao sem personalizar o titulo do release-please.

### 5. Workflow de release-please com GitHub App

Criar `.github/workflows/release-please.yml` com:

- gatilhos `push` em `main` e `workflow_dispatch`;
- `permissions: contents: read` no workflow;
- `environment: release-automation` para acessar `RELEASE_APP_PRIVATE_KEY`;
- action `actions/create-github-app-token` fixada por SHA, com `client-id` vindo de `vars.RELEASE_APP_CLIENT_ID`, `private-key` do secret do environment e `repositories` restrito ao repositorio atual; o `RELEASE_APP_ID` numerico permanece como variable para o bypass de criacao de tags no ruleset;
- action `googleapis/release-please-action` fixada por SHA recebendo somente `token`, `config-file` e `manifest-file`.

O App tem `Contents: Read and write`, `Pull requests: Read and write` e `Issues: Read and write` (se necessario para as labels `autorelease: pending/tagged`) e e instalado somente neste repositorio. Nao havera fallback para PAT.

**Por que:** o GitHub App gera token de curta duracao, e mais restrito que PAT, e eventos criados por ele disparam o CI na PR de release e o workflow de build na release publicada (diferentemente do `GITHUB_TOKEN`).

**Alternativas:** `GITHUB_TOKEN` (nao dispara workflows downstream e nao satisfaz o CI da PR de release); PAT fine-grained (eliminada por requisito de seguranca).

### 6. Workflow de build/upload separado

Criar `.github/workflows/release-build.yml` com:

- gatilho `release: types: [published]` e `workflow_dispatch` com input de tag;
- validacao da tag `^v\d+\.\d+\.\d+$` e de que o commit da tag e alcancavel a partir de `main`;
- job de build em matrix Linux/Windows/macOS com `contents: read`, gerando artifacts;
- job de upload com `contents: write`, `GH_TOKEN: ${{ github.token }}` apenas no passo `gh release upload`, usando `--clobber` para recuperacao idempotente.

Todas as actions serao fixadas por SHA. O `GITHUB_TOKEN` do job de upload e efemero e com escopo apenas de contents, sem PAT adicional.

**Por que:** release-please nao constroi nem anexa binarios; separar build/upload mantem o padrao da ferramenta e permite recuperacao manual e menor privilegio.

**Trade-off:** a GitHub Release fica visivel antes dos assets serem anexados. Se isso for inaceitavel, configurar `draft: true` + `force-tag-creation: true` e publicar o draft depois do upload; isso adiciona um passo e nao e o padrao inicial.

### 7. CI em pull requests e checks leves em branches

`ci.yml` mantem `pull_request` para `main` com `commit-lint` e `quality-gate` (make quality-gate completo em 3.12 e make test em 3.13) e adiciona `push` para branches exceto `main`, `release-please--*` e tags/delecoes. Nesses pushes, executa os checks leves em sequencia `branch-lint` → `branch-complexity` → `branch-test`: `make lint` e `make complexity` em Python 3.12, depois `make test` em matrix 3.12/3.13, com paralelismo apenas entre as versoes do matrix de teste. `commit-lint`, duplication, security, mutation-check e `quality-gate` continuam exclusivos de pull request; `workflow_call`, inputs e exclusoes antigas permanecem removidos.

**Por que:** antecipa feedback de lint/complexity/testes a cada commit sem transformar todo push em gate completo; excluir a branch do release-please evita execucao redundante com o quality gate da PR de release.

**Trade-off:** PRs do mesmo repositorio podem executar os checks leves no push e o quality gate no evento de pull request; os checks leves sao baratos e o gate de merge continua no PR.

### 8. Seguranca de tokens, logs e protecao de branch/tag

- fixar todas as actions por SHA completo de 40 caracteres, com comentario de versao e atualizacao via Dependabot/Renovate;
- remover o PAT `RELEASE_TOKEN`, revogar a PAT na conta e apagar o secret;
- remover auto-merge (`allow_auto_merge=false`) e qualquer `gh pr merge --auto`/force-push;
- ruleset unico da `main`: PR obrigatoria, `required_approving_review_count: 0`, `require_code_owner_review: false`, `require_last_push_approval: false`, `require_extra_approval_for_unattributed_changes: false`, `dismiss_stale_reviews_on_push: true`, `required_review_thread_resolution: true`, historico linear, sem `bypass_actors`, checks obrigatorios `commit-lint`/`quality-gate (3.12)`/`quality-gate (3.13)`; excecao justificada por mantenedor unico e `CODEOWNERS` apenas informativo;
- ruleset de tags `v*` bloqueando atualizacao/exclusao e restringindo criacao a automacao quando suportado;
- remover o ruleset legado `Protect main - Require PR` com bypass de RepositoryRole;
- mascarar tokens: usar apenas fontes ja mascaradas (`secrets.*`/output do `create-github-app-token`), nunca ecoar tokens, nao usar `set -x` em passos com credenciais, nao passar token em CLI/URL, e aplicar `::add-mask::` a tokens derivados dinamicamente;
- `persist-credentials: false` em checkouts que nao fazem push; `GH_TOKEN`/`token` somente no passo que precisa.

**Por que:** fecha as brechas de PAT de longa duracao, tag mutavel de action, auto-merge por bot, bypass de ruleset e vazamento de token em logs, inclusive considerando a issue `googleapis/release-please-action#1225` (ausencia de `core.setSecret()` para o input `token`).

### 9. Remocao de `release/vX.Y.Z` e `chore/release`

O release-please gerencia tag e GitHub Release e nao cria branches historicas. A branch `chore/release` deixa de existir como automacao; branches antigas `release/vX.Y.Z` permanecem como historico ou sao removidas manualmente apos decisao, sem automacao no novo fluxo.

### 10. Versao no `b3-selic-pre.spec`

O spec importa `__version__` de `b3_selic_pre` e usa o valor em `CFBundleShortVersionString`/`CFBundleVersion`, eliminando literais duplicados que o release-please nao atualizaria.

### 11. Excecao de mantenedor unico na protecao da main

**Decisao registrada em 2026-12-14:** o repositorio tem um unico mantenedor humano (`amaurycarvalho`); portanto o ruleset `main-protection` usa `required_approving_review_count: 0`, `require_code_owner_review: false`, `require_last_push_approval: false` e `require_extra_approval_for_unattributed_changes: false`. O `.github/CODEOWNERS` permanece como indicacao de responsabilidade, mas nao bloqueia merge. Continuam obrigatorios: PR, checks `commit-lint`/`quality-gate (3.12)`/`quality-gate (3.13)`, resolucao de threads, historico linear, bloqueio de deletion/non-fast-forward, Squash and Merge, ausencia de `bypass_actors` e auto-merge desabilitado. O merge da PR de release e manual pelo mantenedor. Revisar quando houver um segundo mantenedor com permissao de revisao.

### 12. Gate de PR sem duplicacao de checks estaticos entre versoes Python

O job `quality-gate` continua com matrix `3.12`/`3.13` e os mesmos nomes de checks obrigatorios, mas a execucao e dividida por responsabilidade: em `3.12` roda `make quality-gate` completo (lint, complexity, duplication, test e security); em `3.13` roda apenas `make test`. Cache de `.venv` e upload de `coverage.xml`/`mutation_report.html` permanecem por versao.

**Por que:** lint, complexity, duplication e security nao dependem de forma relevante da versao Python; apenas a suite de testes precisa das duas versoes. A medida elimina um segundo `make quality-gate` completo por PR sem mudar os checks obrigatorios do ruleset.

**Trade-off residual:** PRs de branches do proprio repositorio ainda executam os checks leves do evento `push` (`branch-lint`, `branch-complexity`, `branch-test`) alem do `quality-gate` do PR. Essa duplicacao e aceita deliberadamente para manter o feedback antecipado em todo commit de branch, conforme requisito; PRs de fork e a branch do release-please nao a possuem.

## Risks / Trade-offs

- [Issue #1225 pode expor o input de token em logs da action] → usar token ja mascarado, nunca derivar/imprimir token em shell, fixar a action por SHA, monitorar atualizacoes e auditar logs de execucao.
- [Release publicada antes de os binarios serem anexados] → aceitar a janela curta ou migrar para `draft: true`/`force-tag-creation` com publicacao apos upload.
- [Mudanca de cadencia: `docs`/`chore`/`ci` deixam de gerar release] → atualizar specs/ADR/documentacao e comunicar a mudanca; e o comportamento padrao do release-please.
- [Changelog legado incompativel com o formato do release-please] → arquivar em `CHANGELOG-ARCHIVE.md` antes do primeiro release novo e validar a PR de release.
- [Data do updater generico usa a data do runner/timezone] → aceitar formato UTC do runner ou documentar; validar na primeira PR de release.
- [Mantenedor unico sem aprovacao obrigatoria na `main`] → decisao registrada em 2026-12-14; mitigada por checks obrigatorios, merge manual, auto-merge desabilitado, ausencia de bypass, historico linear e protecao de tags; revisar quando houver segundo mantenedor.
- [GitHub App pode precisar de `Issues: RW` para labels] → validar em teste; conceder apenas se necessario e restringir instalacao ao repositorio.
- [Remocao de `regex de release` antiga pode quebrar validacao de commits antigos] → testes unitarios atualizados para titulos antigos e do release-please.
- [Workflow de build disparado por release fora do padrao] → validacao de regex e ancestralidade em `main` antes do build/upload.
- [Checks leves e quality gate rodarem duas vezes em PRs do mesmo repositorio] → aceitar o feedback antecipado; a branch do release-please e excluida do push para evitar duplicacao no fluxo automatico.
- [Novo formato stateless de installation token do GitHub App (`ghs_`, JWT de ~520 caracteres)] → nao ha suposicoes de tamanho/regex nem armazenamento; validar o uso opaco e o mascaramento nos logs da primeira execucao real, sem fixar o header temporario de override nos workflows.

## Migration Plan

1. Criar o GitHub App `b3-selic-pre-release`, instalar apenas neste repositorio, conceder permissoes minimas e gerar private key. Armazenar `RELEASE_APP_CLIENT_ID` e `RELEASE_APP_ID` em variables e `RELEASE_APP_PRIVATE_KEY` em secret do environment `release-automation` restrito a `main`; o workflow usa `client-id` e o App ID numerico e usado pelo bypass de criacao de tags.
2. Adicionar `CODEOWNERS` como indicacao do mantenedor humano; atualizar `scripts/apply_repository_policy.sh` e aplicar um unico ruleset da `main` com checks obrigatorios, sem bypass, sem auto-merge e com aprovacao/code-owner/last-push/extra desabilitados pela decisao de mantenedor unico; remover o ruleset legado; aplicar ruleset de tags `v*`.
3. Na branch `ci/adopt-release-please`, adicionar `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/release-please.yml` e `.github/workflows/release-build.yml`; remover `.github/workflows/release.yml`, `scripts/release_automation.py` e `tests/test_release_automation.py`.
4. Atualizar `ci.yml` para pull requests em `main` com quality gate completo e checks leves em pushes de branches (exceto `main`, `release-please--*`, tags e delecoes); ajustar `b3-selic-pre.spec` para importar `__version__`; adicionar anotacao `x-release-please-date` em `__init__.py` e `extra-files`; configurar `pull-request-footer`; atualizar `check_commit_message`/`conventional_commits`.
5. Migrar `CHANGELOG.md`: preservar historico em `CHANGELOG-ARCHIVE.md` e deixar o `CHANGELOG.md` no formato do release-please. Atualizar `AGENTS.md`, `CONTRIBUTING.md`, `README.md`, `docs/adrs/ADR-003.md` (ou novo ADR substituindo-o), specs e skills que citam PAT/`chore/release`/`release/v*`.
6. Integrar a PR de migracao por merge manual do mantenedor. Observar o primeiro run do release-please em `main`; se nao houver commits liberaveis desde `1.4.0`, nenhuma PR e criada. Em seguida, um commit `feat`/`fix` deve gerar a PR de release; revisar e mergear manualmente; confirmar tag `vX.Y.Z`, GitHub Release e assets anexados pelo `release-build.yml`.
7. Validar seguranca: conferir que o ruleset aplica a decisao de mantenedor unico (`required_approving_review_count: 0`, code-owner/last-push/extra desabilitados), que o bot nao tem bypass, que o auto-merge esta desabilitado, que tags `v*` sao protegidas, que logs nao exibem tokens e que o workflow de release-please nao tem permissoes de escrita no `GITHUB_TOKEN`.
8. Depois da cutover, revogar a PAT antiga, remover o secret `RELEASE_TOKEN` e limpar branches/automacoes legadas (`chore/release`; branches `release/vX.Y.Z` antigas conforme decisao). Em caso de falha na migracao, manter as tags/releases ja criadas e reverter apenas os arquivos de workflow/configuracao para o commit anterior; nao reescrever tags existentes.
