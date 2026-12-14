# Tasks

## 1. GitHub App, CODEOWNERS e politica de repositorio

- [x] 1.1 Criar o GitHub App `b3-selic-pre-release` com webhook desabilitado, permissoes `Contents: Read and write`, `Pull requests: Read and write` e `Issues: Read and write` somente se exigido pelas labels; instalar apenas em `amaurycarvalho/b3-selic-pre` e gerar a private key; verificar no GitHub que o App nao tem permissoes de Actions/Workflows/Administration/Secrets.
- [x] 1.2 Armazenar `RELEASE_APP_ID` como variable e `RELEASE_APP_PRIVATE_KEY` como secret do environment `release-automation` restrito ao branch `main`; verificar com `gh api repos/amaurycarvalho/b3-selic-pre/environments` e `gh secret list` que o secret nao esta exposto globalmente.
- [x] 1.3 Adicionar `CODEOWNERS` com um mantenedor humano responsavel por `main`/release, mantendo-o como indicacao informativa sem bloquear merge; verificar que o arquivo e reconhecido pelo repositorio e nao inclui o bot como code owner.
- [x] 1.4 Atualizar `scripts/apply_repository_policy.sh` para o novo ruleset unico da `main` (PR obrigatoria, `required_approving_review_count: 0`, `require_code_owner_review: false`, `require_last_push_approval: false`, `require_extra_approval_for_unattributed_changes: false` por decisao registrada de mantenedor unico, dismiss stale, thread resolution, linear history, checks `commit-lint`/`quality-gate (3.12)`/`quality-gate (3.13)`, sem `bypass_actors`, sem auto-merge) e remover o ruleset legado `Protect main - Require PR`; verificar com `gh api repos/amaurycarvalho/b3-selic-pre/rulesets` que resta apenas um ruleset ativo sem bypass.
- [x] 1.5 Configurar ruleset de tags `v*` bloqueando atualizacao/exclusao e restringindo criacao a automacao quando suportado; verificar com `gh api repos/amaurycarvalho/b3-selic-pre/rulesets` que o ruleset de tags esta ativo e que `allow_auto_merge` esta `false`.
- [x] 1.6 Armazenar `RELEASE_APP_CLIENT_ID` como variable do environment `release-automation` com o Client ID do GitHub App (nao o App ID numerico) e usar `client-id` em `.github/workflows/release-please.yml`, mantendo `RELEASE_APP_ID` para o bypass de tags; verificar que o warning de `app-id` depreciado nao aparece.

## 2. Configuracao do release-please e arquivos de versao

- [x] 2.1 Criar `release-please-config.json` com `release-type: python`, pacote raiz `.` (`package-name: b3-selic-pre`, `include-component-in-tag: false`), `extra-files` generico para `src/b3_selic_pre/__init__.py` e `pull-request-footer` com `Assisted-by: release-please`; verificar que o JSON e valido e que a configuracao nao adiciona customizacoes desnecessarias de changelog/titulo.
- [x] 2.2 Criar `.release-please-manifest.json` com `{".": "1.4.0"}`; verificar que o valor coincide com `pyproject.toml` e `src/b3_selic_pre/__init__.py` antes da migracao.
- [x] 2.3 Adicionar a anotacao `# x-release-please-date` na linha de `__release_date__` em `src/b3_selic_pre/__init__.py`, mantendo o formato `YYYY-MM-DD`; verificar que `python -c "import b3_selic_pre; print(b3_selic_pre.__version__, b3_selic_pre.__release_date__)"` continua exibindo os valores atuais.
- [x] 2.4 Atualizar `b3-selic-pre.spec` para derivar `CFBundleShortVersionString` e `CFBundleVersion` de `b3_selic_pre.__version__`; verificar que nao restam literais duplicados de versao no spec e que `make build` gera o binario com os campos de versao esperados.
- [x] 2.5 Migrar o historico do `CHANGELOG.md` atual para `CHANGELOG-ARCHIVE.md` (ou preservar as entradas existentes conforme compatibilidade) e deixar o `CHANGELOG.md` no formato padrao do release-please; verificar que o historico antigo permanece acessivel e que o arquivo novo pode ser atualizado pelo release-please.

## 3. Workflows de release, build e CI

- [x] 3.1 Criar `.github/workflows/release-please.yml` com gatilhos `push` em `main` e `workflow_dispatch`, `permissions: contents: read`, `environment: release-automation`, `actions/create-github-app-token` e `googleapis/release-please-action` ambos fixados por SHA completo, sem `RELEASE_TOKEN`/PAT; verificar que todas as referencias `uses:` usam SHA de 40 caracteres e que o token do App so e usado no passo do release-please.
- [x] 3.2 Criar `.github/workflows/release-build.yml` com gatilhos `release: types: [published]` e `workflow_dispatch`, validacao da tag `^v\d+\.\d+\.\d+$` e ancestralidade em `main`, build matrix Linux/Windows/macOS com `contents: read` e job de upload com `contents: write`, `GH_TOKEN` apenas no passo e `gh release upload --clobber`; verificar YAML valido, actions fixadas por SHA e ausencia de PAT/force-push.
- [x] 3.3 Atualizar `.github/workflows/ci.yml` para `pull_request` em `main` com `commit-lint` e `quality-gate` completos (3.12/3.13) e adicionar checks leves em `push` de branches elegiveis (exceto `main`, `release-please--*`, tags e delecoes): `branch-lint` → `branch-complexity` em Python 3.12 e depois `branch-test` em matrix 3.12/3.13 (paralelismo apenas no matrix de teste), removendo `workflow_call`, inputs e exclusoes antigas; verificar que `permissions: contents: read` permanece explicito e que os jobs de PR nao rodam em push.
- [x] 3.4 Remover `.github/workflows/release.yml`, `scripts/release_automation.py` e `tests/test_release_automation.py`; verificar com busca no repositorio que nao existem referencias operacionais ao fluxo antigo.
- [x] 3.5 Atualizar `scripts/conventional_commits.py` e `scripts/check_commit_message.py` para reconhecer o titulo/commit de release do release-please (`chore(main): release ...`) e o rodape `Assisted-by: release-please`, mantendo a excecao do `Co-authored-by` do `github-actions[bot]` apenas em commits de release; adicionar/ajustar testes em `tests/test_conventional_commits.py` e verificar com `pytest tests/test_conventional_commits.py`.
- [x] 3.6 Evitar duplicidade de checks estaticos no gate de PR: `quality-gate (3.12)` executa `make quality-gate` completo e `quality-gate (3.13)` executa apenas `make test`, mantendo matrix 3.12/3.13, cache, upload de coverage/mutation report e os nomes dos checks obrigatorios; atualizar spec/design/ADR/documentacao e verificar o workflow e `openspec validate --strict`.

## 4. Seguranca do pipeline

- [x] 4.1 Revisar todos os workflows para garantir SHA completo em todas as actions, `permissions` explicitos por workflow/job, `persist-credentials: false` em checkouts sem push e ausencia de `gh pr merge --auto`, `--force`, `--force-with-lease` ou `git push` de automacao; verificar por inspecao e por busca textual nos arquivos `.github/workflows/*.yml`.
- [x] 4.2 Garantir que segredos e tokens nunca sejam ecoados, passados por argumento de CLI/URL ou expostos com `set -x`, e que o token do App venha de fonte ja mascarada; se houver token derivado dinamicamente, adicionar `::add-mask::`; verificar os workflows e auditar os logs da primeira execucao do release-please, incluindo o token stateless `ghs_` (~520 caracteres, JWT) sem suposicoes de tamanho/regex.
- [x] 4.3 Verificar que o workflow de release-please nao concede escrita ao `GITHUB_TOKEN` e que apenas o job de upload do workflow de build tem `contents: write`; confirmar que logs de execucao nao contem o installation token nem a private key.
- [x] 4.4 Remover o secret `RELEASE_TOKEN` e revogar a PAT existente na conta GitHub; verificar com `gh secret list` que o secret nao existe mais e confirmar na conta/API que a PAT foi revogada.

## 5. Documentacao e politica

- [x] 5.1 Atualizar `AGENTS.md`, `CONTRIBUTING.md`, `README.md`, `docs/adrs/ADR-003.md` (ou criar novo ADR supersedendo-o) e `.agents/skills/git-branch-pr-lifecycle/SKILL.md` para descrever o fluxo release-please, GitHub App, merge manual do mantenedor, decisao registrada de mantenedor unico, ausencia de `chore/release`/`release/vX.Y.Z` e `gh release upload`.
- [x] 5.2 Atualizar `scripts/apply_repository_policy.sh` e mensagens documentais para remover referencias a PAT e refletir o ruleset com checks obrigatorios, aprovacao humana desabilitada pela decisao de mantenedor unico, sem bypass e sem auto-merge; verificar com `bash -n scripts/apply_repository_policy.sh`.
- [x] 5.3 Verificar que as specs/skills/documentos nao contem mais instrucoes operacionais conflitantes com `RELEASE_TOKEN`, `scripts/release_automation.py`, auto-merge ou criacao manual/automatica de `release/vX.Y.Z`; referencias historicas permitidas devem estar claramente marcadas como substituidas.

## 6. Validacao e cutover

- [x] 6.1 Executar `openspec validate adopt-release-please --strict` e as validacoes do projeto diretamente relacionadas (`make lint`, `make complexity`, `pytest tests/test_conventional_commits.py` e testes de build/CLI impactados); verificar que todos passam sem warnings de validacao.
- [x] 6.2 Com a PR de migracao integrada por merge manual do mantenedor, observar o primeiro run do release-please em `main`; verificar que commits nao liberaveis nao criam PR de release e que um commit `feat`/`fix` cria PR de release com label `autorelease: pending`, `Assisted-by: release-please`, versao/data/changelog atualizados.
- [x] 6.3 Verificar que o bot nao mergeia automaticamente a PR de release, que o ruleset aplica a decisao de mantenedor unico (`required_approving_review_count: 0`, code-owner/last-push/extra desabilitados), nao tem bypass e mantem auto-merge desabilitado; apos merge manual do mantenedor, verificar tag `vX.Y.Z`, GitHub Release e anexos de Linux/Windows/macOS + `b3-selic-pre.desktop` via `gh release upload`.
- [x] 6.4 Verificar que o workflow de build/upload pode ser reexecutado manualmente para a mesma tag sem duplicar a release e que a validacao de tag rejeita tags fora de `^v\d+\.\d+\.\d+$` ou fora de `main`.
- [x] 6.5 Concluida a cutover, confirmar que `RELEASE_TOKEN` e a PAT antiga estao ausentes/revogados, remover a branch legada `chore/release` e decidir/executar a limpeza das branches antigas `release/v*` preservando tags e GitHub Releases historicos.

## Workflow follow-up

- Arquivar a change apos o merge e as validacoes pos-merge serem concluidas e verificar que as specs principais foram atualizadas pelo archive.
