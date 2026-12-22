# Tasks

## 1. Migration 3 e modelo persistido

- [x] 1.1 Adicionar a migration 3 em `src/b3_selic_pre/infrastructure/persistence/migrations.py` criando `b3_selic_rates` com `reference_date`, `day_252`, `day_360`, `rate_scaled`, `rate_original`, `source`, `fetched_at`, `ttl_minutes` e PK `(reference_date, day_252, day_360)`, com `CHECK` de prazo/TTL/origem; verificar com testes de migração que `user_version` chega a 3, as restrições/PK funcionam, a migração é idempotente e não destrutiva.
- [x] 1.2 Adicionar a validação de taxa híbrida (escala 2 pelo codec central, rejeição de não finito, excesso de casas, formato inválido e overflow) com preservação do literal original, sem alterar a semântica canônica de `to_hybrid`/`from_hybrid`; verificar com testes de round-trip para literais como `13,65`, `14,90` e `10.0` e rejeição de valores acima da escala.
- [x] 1.3 Documentar em `docs/misc/persistence.md` a migration 3, o schema, a escala 2 + literal original, a origem/fetched_at/TTL e o significado de `ttl_minutes`; verificar que os testes de documentação existentes continuam passando e o texto corresponde ao schema.

## 2. Porta, DTOs e repositório de histórico

- [x] 2.1 Criar `src/b3_selic_pre/application/selic_pre/ports.py` com `RateHistoryRepository`, `RateCurveSnapshot`, `RateHistoryEntry` e `RateMaturityPoint`, sem SQL nem `sqlite3`; verificar com testes de contrato/importação e `tests/test_architecture.py`.
- [x] 2.2 Implementar `SqliteRateRepository` em `src/b3_selic_pre/infrastructure/persistence/repositories/rates_repository.py` (e exportar em `repositories/__init__.py`) com SQL estático/parametrizado, validação integral antes da transação, `replace_curve` atômico por data, leitura por data/intervalo/dia útil (`day_252`)/dia corrido (`day_360`), listagem de datas/metadados, ordenação determinística e decodificação do literal original; verificar com testes de integração de round-trip, unicidade, filtros, rollback, preservação de dados anteriores e concorrência.
- [x] 2.3 Documentar em `docs/misc/persistence.md` as consultas e o contrato repository-first do histórico SELIC Pré, incluindo ordenação, metadados e erros de persistência; verificar que os testes de documentação passam.

## 3. Backfill do cache bruto e ponte lazy

- [x] 3.1 Implementar `RateHistoryImporter` em `src/b3_selic_pre/infrastructure/persistence` para importar apenas entradas válidas do cache bruto (`rates/*.json` com schema 2, `complete`, `expected_count` válido, `source` e taxas válidos), ignorando legados/incompletos/malformados sem apagá-los e sem modificar os arquivos; verificar com testes de importação válida, arquivo legado tratado como miss, cache inalterado e preservação de origem/`cached_at`/TTL.
- [x] 3.2 Implementar `RateHistoryBridge` com reconstrução lazy por assinatura dos arquivos brutos, lock dedicado de taxas (sem reutilizar `action.lock` dentro do fluxo que já o segura), importação que não apaga datas do SQLite ausentes do cache bruto e invalidação após escritas; verificar com testes de banco vazio, mudança de cache, datas antigas preservadas, cache inalterado, ausência de reimportação desnecessária e concorrência sem deadlock.
- [x] 3.3 Atualizar `docs/misc/persistence.md` e `docs/misc/datasources.md` explicando o backfill do histórico válido, o tratamento das entradas legadas, o papel do cache bruto como auditoria/fallback e a sobrevivência do histórico ao housekeeping; verificar que os testes de documentação e links continuam válidos.

## 4. Cliente repository-first, erros e composition roots

- [x] 4.1 Integrar o repositório em `CachedB3Client` (`src/b3_selic_pre/infrastructure/cached_client.py`) com leitura repository-first e fallback ao cache bruto, TTL apenas para a data corrente (usando `fetched_at`/`ttl_minutes`), `force=True` ignorando cache/repositório e atualizando ambos só com curva válida, `fetch_historical_rates` por data local-first, `cached_rate_dates`/`read_cached_rates` repository-first e rótulos de origem preservados; verificar com testes de leitura local sem rede, fallback, expiração de hoje, data passada válida, refresh forçado válido/inválido e resumo de origem.
- [x] 4.2 Isolar falhas de persistência no caminho de escrita/leitura: `PersistenceError` distinto de `CommunicationError`/erro de fonte, bruto preservado, dados anteriores intactos, resultado adquirido ainda utilizável, erro registrado em log e fallback de leitura para o bruto; verificar com testes de falha injetada, rollback e preservação do arquivo bruto.
- [x] 4.3 Criar a fábrica de serviços de taxas (por exemplo `build_rates_services`) montando banco lazy, repositório, importer/bridge, cache e cliente com injeção de `repository=`, `database=`, `cache_dir=` e adaptadores falsos, preservando `CachedB3Client(cache_dir=...)` sem repositório para testes existentes; conectar `presentation/cli.py` e `presentation/gui/launch.py` à fábrica; verificar com testes de composição, CLI e GUI headless que o banco é usado de forma lazy e os fluxos existentes não mudam.
- [x] 4.4 Atualizar `docs/misc/datasources.md` e `docs/misc/cli.md` para descrever a leitura repository-first, TTL da data corrente, `--no-cache`/`force`, rótulos de origem e o que permanece no cache bruto; verificar que os testes de documentação passam.

## 5. Evolução, amostragem e MCP via repositório

- [x] 5.1 Ligar a evolução e a amostragem ao repositório local em `presentation/evolution_display.py`/`presentation/gui/chart.py` (mantendo `application/evolution_*.py` puros), incluindo janela `Tudo` com datas persistidas além da retenção bruta; verificar com testes de equivalência dos estilos `Semanal`, `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório` e `Mediana`, rótulos de legenda, estado vazio, ausência de rede e troca de janela/amostragem sem gravação.
- [x] 5.2 Implementar o adaptador/serviço repository-first para o MCP e conectá-lo em `presentation/cli.py` (`_run_mcp`), `presentation/mcp/dispatch.py`/`context.py`, preservando `listar_datas`, `data_referencia`, `consultar_curva`, `evolucao`, exportações e payloads atuais (`cached_at`, `fonte`, contagens, `datas_indisponiveis`), com fallback para o cache bruto e backfill lazy; verificar com `tests/test_mcp_server.py` e novos testes de leitura local sem rede/fallback.
- [x] 5.3 Atualizar `docs/misc/mcp.md`, `docs/misc/persistence.md` e `docs/misc/datasources.md` onde houver descrição da leitura apenas do cache bruto, mencionando o repositório SQLite e a janela de evolução; verificar que os testes de documentação passam.

## 6. Verificação final e guardas

- [x] 6.1 Revisar/estender as guardas de arquitetura e segurança: `application`/`domain` sem `sqlite3` ou SQL, `sqlite3.connect` apenas em `database.py`, SQL estático no novo repositório/importador (sem SQL dinâmico), migration 3 coberta pela allowlist de DDL e nenhuma superfície de SQL arbitrário exposta em GUI/CLI/MCP/configuração; verificar com `tests/test_architecture.py` e testes de segurança/validação da persistência.
- [x] 6.2 Executar `make lint`, `make complexity` e a suíte completa (`make test`), justificando a suíte completa pelas mudanças compartilhadas em migração, portas, fábricas, cliente, MCP e apresentação; verificar que tudo passa sem aumentar o orçamento de testes de UI.
- [x] 6.3 Executar smoke manual headless/GUI com o cache existente sem rede: confirmar migração do banco para `user_version = 3`, importação das entradas v2 válidas, consulta de curva/evolução e amostragem a partir do repositório, preservação de rótulos/TTL e arquivos `rates/*.json` inalterados; registrar o resultado.

## Workflow follow-up

- Abrir pull request com título Conventional Commits (`feat(...): ...`) e creditar o agente com `Assisted-by: opencode`.
- Após revisão e Squash and Merge, arquivar a change e sincronizar as specs principais.
