## Why

O fluxo atual de CI/CD reimplementa manualmente um modelo semelhante ao release-please (`scripts/release_automation.py` + `.github/workflows/release.yml`), com estado derivado de tags e da mensagem do HEAD, execução duplicada de quality gates em `main` e no commit de release, uso de PAT de longa duração (`RELEASE_TOKEN`), force-push e possibilidade de auto-merge sem aprovação humana. Isso aumenta o custo de manutenção e a superfície de risco do pipeline.

Adotar o release-please como padrão de mercado reduz código próprio de release, alinha versionamento/changelog/PR/tag/GitHub Release ao comportamento oficial da ferramenta e permite endurecer o pipeline com GitHub App de escopo mínimo, actions fixadas por SHA, proteção da `main` com checks obrigatórios/merge manual e upload de assets via `gh release upload`.

## What Changes

- **BREAKING**: substituir a automação própria de release por `googleapis/release-please-action` com configuração mínima (`release-please-config.json` e `.release-please-manifest.json`, `release-type: python`, `include-component-in-tag: false`, versão inicial `1.4.0`).
- Adotar o versionamento e o changelog padrão do release-please: apenas commits convencionais relevantes geram release; `docs`, `chore`, `ci`, `test`, `refactor`, `build` deixam de gerar patch release; o `CHANGELOG.md` passa ao formato padrão do release-please.
- Manter `__release_date__` por meio de updater de arquivo extra configurado no release-please (`extra-files` com updater genérico e anotação `x-release-please-date`), sem criar plugin externo.
- Configurar `pull-request-footer` para creditar a automação com `Assisted-by: release-please` e manter a validação de trailers.
- Remover o auto-merge do fluxo de release e exigir merge manual na `main`, sem bypass para bot/role; como há um único mantenedor humano, não exigir aprovação humana/code owner no ruleset (decisão registrada em ADR-003/design/specs).
- **BREAKING**: substituir o PAT `RELEASE_TOKEN` por GitHub App instalado apenas neste repositório, com token de curta duração gerado por `actions/create-github-app-token`; revogar e remover a PAT existente.
- Fixar todas as actions por SHA completo e adotar permissões mínimas por workflow/job (`contents: read` por padrão; `contents: write` somente no job de upload).
- Simplificar `ci.yml` para pull requests em `main` com `commit-lint` e `quality-gate` completos, removendo `workflow_call`, e adicionar checks leves em pushes de branches elegíveis (exceto `main` e `release-please--*`): `lint` e `complexity` em Python 3.12 e testes em 3.12/3.13.
- Adicionar workflow separado de build/upload disparado por `release: published`, usando `gh release upload` com o `GITHUB_TOKEN` efêmero do job de upload.
- **BREAKING**: deixar de criar/atualizar a branch histórica `release/vX.Y.Z`; o histórico de release passa a ser o conjunto tag `vX.Y.Z` + GitHub Release mantido pelo release-please.
- Remover `scripts/release_automation.py`, `tests/test_release_automation.py`, o workflow antigo `release.yml`, o secret `RELEASE_TOKEN`, branches/automações legadas e referências documentais ao fluxo anterior.
- Tornar `b3-selic-pre.spec` livre de versão duplicada, importando `__version__` no build, e ajustar `check_commit_message` para reconhecer o título/commit gerado pelo release-please.
- Atualizar a política de repositório (`scripts/apply_repository_policy.sh` e ruleset real) para exigir checks obrigatórios e merge manual, manter sem bypass/auto-merge, bloquear movimentação/exclusão de tags `v*` e registrar a exceção de mantenedor único sem aprovação obrigatória.

## Capabilities

### New Capabilities

- `release-supply-chain-security`: controles de segurança do pipeline de release — SHA pinning de actions, GitHub App de escopo mínimo, permissões mínimas de tokens, mascaramento de logs, proteção da branch `main`/tags e remoção de PAT/force-push/auto-merge.

### Modified Capabilities

- `release-automation`: versionamento, changelog, PR de release, tag e GitHub Release passam a ser gerados pelo release-please; `__release_date__` é mantido via updater genérico de arquivo extra; build/upload de binários vira workflow separado com `gh release upload`; remove `release/vX.Y.Z` e a automação Python própria.
- `ci-quality-gate`: CI mantém `commit-lint` e `quality-gate` completos em pull requests para `main` (`make quality-gate` em 3.12 e `make test` em 3.13 para evitar duplicar checks estáticos entre versões) e adiciona checks leves em pushes de branches elegíveis (`lint` → `complexity` → `test` 3.12/3.13), sem `workflow_call`; mantém os checks de PR como obrigatórios na `main`.
- `commit-conventions`: exceção de commit automático de release passa a reconhecer o título/commit do release-please e o rodapé `Assisted-by: release-please`; mantém validação de trailers.
- `package-structure`: consumidores de pacote/build deixam de referenciar `scripts/release_automation.py` e `release.yml`; spec/bundle usa `__version__` e workflows refletem o novo fluxo.

## Impact

- **Removidos**: `.github/workflows/release.yml`, `scripts/release_automation.py`, `tests/test_release_automation.py`, secret PAT `RELEASE_TOKEN`, branch/force-push `chore/release`, criação de `release/vX.Y.Z`.
- **Adicionados**: `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/release-please.yml`, `.github/workflows/release-build.yml`, `CODEOWNERS` (indicação do mantenedor humano responsável, sem bloquear merge).
- **Atualizados**: `.github/workflows/ci.yml`, `b3-selic-pre.spec`, `src/b3_selic_pre/__init__.py` (anotação do updater de data), `scripts/check_commit_message.py`/`scripts/conventional_commits.py`, `scripts/apply_repository_policy.sh`, `AGENTS.md`, `CONTRIBUTING.md`, `README.md`, `docs/adrs/ADR-003.md` (substituído/supersedido), specs e skills que citam `RELEASE_TOKEN`, `chore/release` ou `release/v*`.
- **Segurança/externo**: GitHub App com `Contents: RW`, `Pull requests: RW` e `Issues: RW` somente se necessário para labels; secrets em environment `release-automation` restrito a `main`; actions fixadas por SHA; ruleset único sem bypass, com checks obrigatórios, aprovação humana desabilitada por decisão de mantenedor único e auto-merge desabilitado.
- **Operação**: PR de release passa a aguardar merge manual do mantenedor; assets são anexados à GitHub Release pelo workflow de build após o evento `release: published`.
