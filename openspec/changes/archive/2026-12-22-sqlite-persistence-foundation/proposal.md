# Proposal

## Why

Hoje a aplicação persiste dados normalizados e derivados em arquivos JSON/CSV
independentes sob `$XDG_CACHE_HOME/b3-selic-pre/`, sem um repositório
estruturado, transacional e consultável. Consolidar a persistência local em
SQLite exige uma fundação própria — conexão centralizada, migrações versionadas,
backup/integridade, representação decimal exata e configuração defensiva — antes
de migrar qualquer domínio (Tesouro, mercado, SELIC Pré).

Esta change implementa somente essa fundação, sem alterar o comportamento
funcional de aquisição, analytics, GUI ou CLI.

## What Changes

- **BREAKING** (estrutura interna): adicionar `infrastructure/persistence/` como
  único ponto de acesso ao SQLite, com criação automática do banco em
  `$XDG_DATA_HOME/b3-selic-pre/database/b3-selic-pre.db` (e `data_base()` em
  `xdg.py`, com política por plataforma), preservando os caches brutos em
  `$XDG_CACHE_HOME`.
- **BREAKING** (governança): `application` SHALL NOT importar `sqlite3`; somente
  `infrastructure/persistence/database.py` pode chamar `sqlite3.connect`; nenhum
  módulo pode chamar `enable_load_extension(True)`; montagem dinâmica de SQL só é
  permitida em DDL de migrações allowlistada.
- Criar gerenciamento de conexões e transações com `WAL`, `foreign_keys`,
  `busy_timeout`, conexão por unidade de trabalho e transações curtas; locks de
  ação existentes continuam guardando a orquestração de aquisição.
- Criar sistema de migrações versionadas via `PRAGMA user_version`, transacional
  e append-only, sem migrações destrutivas automáticas.
- Criar backup com `Connection.backup()`, verificação com `PRAGMA integrity_check`
  e política de recuperação explícita (sem descartar banco corrompido).
- Definir a estratégia centralizada de dados decimais: `INTEGER` escalado como
  padrão, `TEXT` para precisão variável, `REAL` apenas para derivados
  explicitamente aproximados e híbrido somente para `b3_selic_rates.rate`; escala
  documentada por campo e sujeita a profiling dos arquivos brutos.
- Endurecer a superfície de ataque do SQLite: extensões desativadas, opções
  defensivas (`DEFENSIVE`, `TRUSTED_SCHEMA`, `trusted_schema`, `foreign_keys`),
  limites de execução via `setlimit`, consultas parametrizadas, allowlist de
  identificadores e validação de entradas externas antes da persistência.
- Adicionar diagnóstico headless com versão efetiva do SQLite/Python,
  disponibilidade e aplicação das opções defensivas, limites e estado de
  extensões, exposto por comando CLI.
- Criar portas de repositório em `application/<domain>/ports.py` e adaptadores
  em `infrastructure/persistence/repositories/` como contrato-base, sem migrar
  ainda os domínios existentes.
- Fora de escopo: permissões de arquivo (`chmod`), testes no binário PyInstaller,
  migração de dados de qualquer domínio, remoção de caches derivados, alteração
  de regras financeiras, schema definitivo das fases 2–5, atualização ou
  recompilação do SQLite, ORM e novas dependências.

## Capabilities

### New Capabilities
- `local-database`: fundação de persistência local em SQLite — localização e
  criação do banco, conexão/transação, migrações versionadas, backup e
  integridade, convenção decimal centralizada, configuração defensiva e
  diagnóstico.

### Modified Capabilities
- `architecture-governance`: novas regras de guarda para encapsulamento do
  SQLite, proibição de `sqlite3` em `application` e proibição de SQL dinâmico
  fora de DDL allowlistada.

## Impact

- Código: `src/b3_selic_pre/infrastructure/xdg.py`,
  `src/b3_selic_pre/infrastructure/persistence/*`,
  `src/b3_selic_pre/application/*/ports.py`, `presentation/cli.py` (diagnóstico)
  e `tests/test_architecture.py`.
- Testes: novos testes unitários e de integração de persistência, codec decimal,
  segurança e migrações; testes de arquitetura estendidos.
- Documentação: ADR da persistência SQLite e registro de escalas decimais.
- Sem mudança de comportamento funcional, sem novas dependências e sem
  alteração dos caches brutos ou dos arquivos de configuração existentes.
