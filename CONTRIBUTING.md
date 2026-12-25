# Contribuindo com o b3-selic-pre

Obrigado por contribuir. Este documento descreve como usuários podem abrir
issues e como desenvolvedores podem preparar o ambiente, integrar mudanças e
acompanhar o processo de release.

Ao participar, siga o [Código de Conduta](CODE_OF_CONDUCT.md).

---

## 🧑‍💻 Para usuários: abrindo issues

Antes de abrir uma issue, procure uma existente na
[lista de issues](https://github.com/amaurycarvalho/b3-selic-pre/issues).

Ao abrir uma issue, inclua:

- a versão exibida por `b3-selic-pre --version` e a plataforma usada (Linux,
  Windows ou macOS);
- o comando da CLI ou o caminho seguido na interface gráfica;
- os passos para reproduzir o problema;
- o comportamento esperado e o comportamento observado;
- mensagens de erro ou trechos de log relevantes, sem dados sensíveis.

Use as issues para relatar bugs, sugerir melhorias e tirar dúvidas sobre o uso.

---

## 👨‍🔧 Para desenvolvedores: preparando o ambiente

### Baixando o código fonte

```bash
git clone https://github.com/amaurycarvalho/b3-selic-pre.git
cd b3-selic-pre
```

Requisitos:

- Python 3.12+;
- `make` e `git`;
- no Linux, `python3-tk` para a interface gráfica;
- as dependências Python são instaladas no `.venv/` pelo Makefile.

### Instalando e compilando

```bash
make install   # cria .venv/ e instala dependências de desenvolvimento
make build     # gera o executável em dist/
```

O executável é gerado em `dist/b3-selic-pre` (Linux/macOS) ou
`dist/b3-selic-pre.exe` (Windows).

### Qualidade e testes

```bash
make lint
make test
```

O _quality gate_ impõe limites para complexidade, duplicação, cobertura, mutação
e segurança (RFC-002):

```bash
make quality-gate
```

Verificações individuais: `make complexity`, `make duplication`,
`make mutation-check` e `make security`. Saiba mais em
[Quality Gate](docs/adrs/ADR-002.md).

### Persistência local

A fundação de persistência em SQLite, as guardas de arquitetura para
`sqlite3`/SQL dinâmico, o codec decimal, os limites defensivos, a fábrica de
repositórios, a política de retenção/TTL dos brutos, as migrações 1–5, a
auditoria/backfill de migração, o cache derivado de mercado em SQLite, o
housekeeping seguro de artefatos legados e a recuperação por backup estão
documentados em
[docs/misc/persistence.md](docs/misc/persistence.md) e na
[ADR-004](docs/adrs/ADR-004.md). Dados normalizados ficam em
`<data_base>/b3-selic-pre/database/b3-selic-pre.db` (backups em `backups/`); os
caches brutos ficam em `$XDG_CACHE_HOME/b3-selic-pre/` (`rates/`, `tesouro/`,
`market/raw/`, `calendar/`) e expiram após 30 dias pós-verificação (90 dias para
M2 e snapshots mensais), quando a recuperação passa a depender do SQLite ou de
um backup. Mudanças em `infrastructure/persistence/` devem respeitar a política
de backup/recuperação e executar os testes de persistência e arquitetura:

```bash
make lint
make complexity
.venv/bin/python3 -m pytest tests/test_persistence_migrations.py   tests/test_persistence_backup.py tests/test_persistence_concurrency.py   tests/test_persistence_integration.py tests/test_architecture.py
make test  # quando a mudança tocar contratos compartilhados
```

### Critérios TRIMS e testes de migração legada

Os testes seguem TRIMS: Targeted (um comportamento/invariante por teste, sem
cobertura especulativa), Reliable (determinísticos, isolados de rede, relógio
real, estado global e sleeps), Informative (nome e asserções explicam o
comportamento e a invariante violada), Maintainable (acoplados apenas a caminhos
e contratos suportados, com fixtures compartilhadas) e Speedy (headless por
padrão, rápidos e sem redundância). Remova testes/importações de caminhos legados
aposentados junto com o código e mantenha o orçamento de testes de UI
(`tests/test_ui_test_budget.py`) sem aumentar.

Testes de compatibilidade com formatos legados ainda suportados (migração de
taxas v1, JSON legado de calendário, artefatos legados) são marcados com
`@pytest.mark.legacy_migration` para revisão periódica e devem ser removidos na
mesma mudança que encerrar o suporte:

```bash
.venv/bin/python3 -m pytest -m legacy_migration
```

Comandos úteis de verificação local (sempre com caminhos XDG temporários):
`b3-selic-pre auditoria-migracao`, `b3-selic-pre auditoria-migracao
--backfill-verificacao` e `b3-selic-pre limpeza-legado` (simulação) /
`--executar`.

Para desenvolvimento local, use `make install` e rode a CLI/GUI pelo `.venv`
com caminhos XDG temporários (por exemplo `XDG_DATA_HOME` e `XDG_CACHE_HOME`
apontando para um diretório temporário) ao testar migrações ou housekeeping
destrutivo.

O CI executa `commit-lint` e `quality-gate` nas pull requests para `main`:
`make quality-gate` completo em Python 3.12 e `make test` em Python 3.13, para
evitar duplicar lint, complexity, duplication e security entre versões. Em pushes
de branches (exceto `main` e branches `release-please--*`), executa em sequência
`branch-lint` → `branch-complexity` → `branch-test` (3.12 e 3.13).

### Mutation testing

Garanta que as ferramentas estejam instaladas:

```bash
make install-quality-tools
```

Execute localmente (pode levar muito tempo e exigir processamento
significativo):

```bash
make mutation-run
make mutation-results
```

Por fim, execute novamente os testes de mutação e verifique se eles passam pelo
_quality gate_.

### Como usar a partir do código fonte

Via binário do ambiente virtual:

```bash
.venv/bin/b3-selic-pre                              # interface gráfica
.venv/bin/b3-selic-pre gui                          # interface gráfica
.venv/bin/b3-selic-pre consultar --data 2026-06-10  # curva curta
.venv/bin/b3-selic-pre consultar --data 2026-06-10 --curva longa
.venv/bin/b3-selic-pre atualizar --data 2026-06-10   # evolução + análise
.venv/bin/b3-selic-pre exportar --curva ambas --analise --saida exports/
.venv/bin/b3-selic-pre criar-atalho                  # atalho no desktop (Linux)
.venv/bin/b3-selic-pre --help
.venv/bin/b3-selic-pre --version
```

Ou via módulo Python:

```bash
.venv/bin/python3 -m b3_selic_pre
.venv/bin/python3 -m b3_selic_pre consultar --data 2026-06-10
```

A partir do executável gerado pelo Makefile:

```bash
dist/b3-selic-pre gui
dist/b3-selic-pre consultar --data 2026-06-10
```

## Fluxo de pull requests

Toda alteração parte de uma branch criada a partir de `main` e é integrada em
`main` por pull request com **Squash and Merge**. Push direto em `main` é
bloqueado e o histórico de `main` é linear. A `main` exige os checks
`commit-lint`, `quality-gate (3.12)` e `quality-gate (3.13)`.

### Conventional Commits e Semantic Versioning

O título da PR vira o commit squash e deve seguir
[Conventional Commits](https://www.conventionalcommits.org/), por exemplo
`feat(ui): adiciona aba` ou `fix(tesouro): corrige status`. Todos os commits da
branch também devem seguir o padrão.

O tipo do commit define a próxima versão
[Semantic Versioning](https://semver.org/):

- breaking change (`!` ou rodapé `BREAKING CHANGE:`) incrementa major;
- `feat` incrementa minor;
- `fix`, `perf` e `revert` incrementam patch;
- `docs`, `chore`, `ci`, `test`, `refactor`, `build` e `style` não geram
  release por si sós.

### Estratégia de release: release-please e Keep a Changelog

O projeto usa o [release-please](https://github.com/googleapis/release-please)
como estratégia de release. Ele mantém o `CHANGELOG.md` automaticamente no
formato [Keep a Changelog](https://keepachangelog.com/), que não deve ser editado
à mão. O histórico anterior à adoção do release-please está em
`CHANGELOG-ARCHIVE.md`.

Após o merge em `main`, `.github/workflows/release-please.yml` calcula a próxima
versão, atualiza o changelog e abre ou atualiza a PR de release
`chore(main): release b3-selic-pre vX.Y.Z`, com rodapé
`Assisted-by: release-please`. A PR é integrada por Squash and Merge manual
pelo mantenedor; auto-merge é desabilitado e não existem branches
`chore/release` ou `release/vX.Y.Z`.

### Commit trailers

A autoria usa trailers distintos:

- `Co-authored-by: Nome <email>` somente para coautores humanos;
- `Assisted-by: <ferramenta-ou-agente>` para ferramentas e agentes de IA.

Ferramentas e agentes de IA nunca devem aparecer em `Co-authored-by`. Exceção:
em commits automáticos de release do release-please, como
`chore(main): release b3-selic-pre vX.Y.Z`, o GitHub pode adicionar
`Co-authored-by: github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`.
A validação ignora esse trailer específico apenas nesses commits de release; a
automação continua creditada com `Assisted-by: release-please`.

Valide a mensagem localmente com:

```bash
.venv/bin/python3 -m scripts.check_commit_message --message "feat: minha mudança"
```

Detalhes do fluxo de release em [ADR-003](docs/adrs/ADR-003.md) e das regras de
documentação da interface em [Painéis](docs/misc/panels.md), [CLI](docs/misc/cli.md)
e [Servidor MCP](docs/misc/mcp.md).
