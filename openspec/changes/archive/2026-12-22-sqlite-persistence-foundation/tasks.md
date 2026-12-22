# Tasks

## 1. Caminho de dados, erros e ADR

- [x] 1.1 Adicionar `data_base()` em `src/b3_selic_pre/infrastructure/xdg.py` seguindo a política por plataforma (Linux `XDG_DATA_HOME`/`~/.local/share`, Windows `LOCALAPPDATA`, macOS `~/Library/Application Support`); verificar com testes que cobrem override de `XDG_DATA_HOME`, fallback padrão e ramificação por SO (monkeypatch) em `tests/test_xdg.py`.
- [x] 1.2 Adicionar `PersistenceError` (e subclasses operacionais necessárias) em `src/b3_selic_pre/application/errors.py`, distinto de `CommunicationError`; verificar por teste em `tests/test_application_errors.py` que não herda de `CommunicationError` e que a CLI não o classifica como erro de comunicação.
- [x] 1.3 Registrar a decisão arquitetural em `docs/adrs/ADR-004.md` (camadas, localização, conexão/transação, decimal, segurança e itens fora de escopo); verificar pela presença do ADR coerente com `design.md`.

## 2. Conexão, transação e concorrência

- [x] 2.1 Implementar `src/b3_selic_pre/infrastructure/persistence/database.py` como único ponto de `sqlite3.connect`, com conexão por unidade de trabalho e aplicação de `foreign_keys=ON`, `journal_mode=WAL` e `busy_timeout=5000`; verificar por testes de criação automática, reabertura e PRAGMAs em toda conexão em `tests/test_persistence_database.py`.
- [x] 2.2 Implementar `src/b3_selic_pre/infrastructure/persistence/transaction.py` com transações explícitas (commit/rollback) e sem manter transação aberta durante trabalho externo; verificar rollback em falha e ausência de transação durante operação externa simulada em `tests/test_persistence_transactions.py`.
- [x] 2.3 Mapear `SQLITE_BUSY`/erros operacionais para `PersistenceError`, mantendo `busy_timeout` configurável internamente; verificar timeout explícito e recuperação após encerramento inesperado no meio de uma escrita em `tests/test_persistence_concurrency.py`.
- [x] 2.4 Garantir leitores concorrentes e escritores serializados em WAL, inclusive inicialização simultânea de GUI/CLI, e ordem `ActionLock` → transação curta → liberar; verificar por testes de concorrência em `tests/test_persistence_concurrency.py`.

## 3. Migrações versionadas

- [x] 3.1 Implementar `src/b3_selic_pre/infrastructure/persistence/migrations.py` com `PRAGMA user_version`, registro ordenado append-only e aplicação somente das pendentes; verificar migrações sequenciais e idempotência em `tests/test_persistence_migrations.py`.
- [x] 3.2 Garantir aplicação transacional com rollback em falha e preservação da versão anterior, e que migração destrutiva não roda automaticamente; verificar com migração inválida e migração marcada como destrutiva em `tests/test_persistence_migrations.py`.
- [x] 3.3 Suportar inicialização concorrente idempotente (GUI e CLI) sem estado parcialmente migrado; verificar com dois inicializadores simultâneos em `tests/test_persistence_migrations.py`.

## 4. Integridade, backup e recuperação

- [x] 4.1 Implementar verificação com `PRAGMA integrity_check` em `src/b3_selic_pre/infrastructure/persistence/integrity.py`; verificar detecção de banco corrompido com erro explícito e sem descarte silencioso em `tests/test_persistence_backup.py`.
- [x] 4.2 Implementar backup via `Connection.backup()` em `src/b3_selic_pre/infrastructure/persistence/backup.py` (nunca cópia do arquivo ativo) e restauração validada; verificar backup com WAL ativo, restauração consistente e configuração centralizada na conexão auxiliar em `tests/test_persistence_backup.py`.
- [x] 4.3 Documentar procedimento de backup/restauração/recuperação em `docs/misc/persistence.md`; verificar que o documento descreve comandos/etapas e a origem em backup ou arquivos brutos.

## 5. Codec decimal e escalas

- [x] 5.1 Implementar `src/b3_selic_pre/infrastructure/persistence/decimal_codec.py` com conversão `Decimal ↔ INTEGER escalado` e `Decimal ↔ TEXT canônico`, validação de finitude/escala/limite int64/nulo, sem `float` e sem arredondamento silencioso; verificar round-trips, positivos/negativos/zero, casas variadas, limites, overflow, precisão excedente, valores muito pequenos/grandes, nulo e notação científica em `tests/test_decimal_codec.py`.
- [x] 5.2 Criar registro de escalas por campo e política de arredondamento explícita, documentados em `docs/misc/persistence.md`, incluindo escala por série para a futura `market_series`; verificar por testes que escala ausente/inválida é rejeitada em `tests/test_decimal_codec.py`.
- [x] 5.3 Integrar o codec a um repositório de teste em banco temporário, verificando ordenação/comparação numérica em SQL, `SUM` inteiro com divisão `Decimal` (sem `AVG` para exatidão) e consistência de estratégia híbrida escalado+original; verificar em `tests/test_decimal_codec.py`.

## 6. Superfície de ataque, SQL seguro e validação

- [x] 6.1 Configurar em toda conexão o carregamento de extensões desligado (`enable_load_extension(False)` + `SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION`) e as opções defensivas suportadas (`DEFENSIVE`, `TRUSTED_SCHEMA`, `trusted_schema=OFF`, `foreign_keys=ON`) com sondagem por opção; verificar aplicação em conexões normais, auxiliares, de backup e teste, e registro de opção indisponível sem bloqueio, em `tests/test_persistence_security.py`.
- [x] 6.2 Aplicar `setlimit` com os limites documentados (SQL 1 MB, LENGTH 10 MB, COLUMN 200, EXPR_DEPTH 100, COMPOUND_SELECT 50, ATTACHED 0, TRIGGER_DEPTH 50) e registrar os efetivos; verificar por `getlimit` e compatibilidade com operações reais/migrações em `tests/test_persistence_security.py`, e documentar a tabela de limites em `docs/misc/persistence.md`.
- [x] 6.3 Adicionar guardas estáticas em `tests/test_architecture.py`: `sqlite3` proibido em `application`; `sqlite3.connect` apenas em `persistence/database.py`; `enable_load_extension(True)` proibido; SQL dinâmico proibido na persistência fora de DDL de migração allowlistada; verificar que violações falham e a allowlist de migração passa.
- [x] 6.4 Adicionar utilidade de identificadores permitidos e garantir consultas parametrizadas; verificar rejeição de identificador fora da allowlist e que valor externo não altera a estrutura do SQL em `tests/test_persistence_security.py`.
- [x] 6.5 Corrigir lacunas de validação antes da persistência: rejeitar `Decimal` não finito/fora de escala/limite no parser do Tesouro, validar formato/tamanho de `rate` no parser da B3 e impor tetos de payload/linhas nos parsers; verificar entradas malformadas/oversized rejeitadas e preservação dos arquivos brutos fora do banco em `tests/test_persistence_validation.py`.
- [x] 6.6 Garantir que o caminho do banco em produção deriva somente de `data_base()`, que não há abertura de SQLite de terceiro na conexão principal e que falha de persistência não é reportada como falha de fonte nem apaga bruto válido; verificar em `tests/test_persistence_validation.py`.

## 7. Diagnóstico e CLI

- [x] 7.1 Implementar `src/b3_selic_pre/infrastructure/persistence/diagnostics.py` headless retornando versão efetiva do SQLite (`sqlite3.sqlite_version`), versão do Python (`sys.version`), disponibilidade/aplicação das DBCONFIG, limites efetivos e estado do carregamento de extensões, sem bloquear por versão e sem depender de caminhos de desenvolvimento; verificar campos e cenário de opção indisponível em `tests/test_persistence_diagnostics.py`.
- [x] 7.2 Expor o diagnóstico por comando CLI em `presentation/cli.py`/`cli_parser.py`, sem expor SQL arbitrário; verificar saída JSON e código de retorno em `tests/test_persistence_diagnostics.py` e documentar o comando em `docs/misc/cli.md`.

## 8. Portas, fábrica e integração

- [x] 8.1 Criar a fábrica de persistência em `src/b3_selic_pre/infrastructure/persistence/factory.py` com criação lazy/migração no primeiro uso e injeção de `Database`/repositórios; verificar em `tests/test_persistence_integration.py` que fábricas existentes continuam funcionando e aceitam repositório injetado.
- [x] 8.2 Documentar em `docs/misc/persistence.md` e `README.md` a estrutura de diretórios, o que fica no SQLite e o que permanece em arquivos, e o padrão de portas/repositórios; verificar que a documentação corresponde aos caminhos e comandos implementados.
- [x] 8.3 Consolidar `docs/misc/persistence.md` com a visão geral da base SQLite (localização, conexão/transação, migrações, backup/recuperação, escalas decimais, limites/segurança e diagnóstico) e adicionar referência a esse arquivo em `CONTRIBUTING.md` e `docs/misc/datasources.md`; verificar que os links apontam para `docs/misc/persistence.md` e que o conteúdo corresponde ao implementado.

## 9. Verificação de integração

- [x] 9.1 Executar `make lint`, `make complexity` e a suíte completa de testes (`make test`), justificando a suíte completa pelas mudanças compartilhadas (`xdg.py`, `application/errors.py`, `presentation/cli.py`, contrato de arquitetura); verificar que todos passam.

## Workflow follow-up

- Abrir pull request com título Conventional Commits (`feat!: ...`) e creditar o agente com `Assisted-by: opencode`.
- Após revisão e Squash and Merge, arquivar a change e sincronizar as specs principais.
