# Tasks

## 1. Feriados em SQLite

- [x] 1.1 Criar a migração append-only 4 com `holiday_years`, `holidays`, o índice `idx_holidays_year` e a tabela de apoio `raw_cache_state`; verificar com `pytest tests/test_persistence_migrations.py` e um teste novo de schema/roundtrip de feriados.
- [x] 1.2 Implementar `SqliteHolidayRepository` em `infrastructure/persistence/repositories/calendar_repository.py`, cobrindo TTL por recência, cache negativo, `published`, fallback, housekeeping de três anos e lock; verificar com testes novos de aplicação/infraestrutura do calendário e `pytest tests/test_calendar_application.py`.
- [x] 1.3 Implementar a importação lazy/read-only do JSON legado de feriados, inferindo os recessos B3 conhecidos e preservando os arquivos; verificar com testes de migração que cubram ano válido, arquivo inválido, ano já persistido e JSON não alterado.
- [x] 1.4 Adicionar categoria `ANBIMA`/`B3` ao parser/domínio e propagar a origem por item para CLI, MCP, view-model e exportação; atualizar `tests/test_calendar_infrastructure.py`, `test_calendar_cli.py`, `test_calendar_mcp.py` e `test_calendar_presentation.py`, removendo os testes de `HolidayCache` JSON substituídos; verificar com os testes de calendário e pelo menos um teste de item B3 em listagem/exportação.
- [x] 1.5 Atualizar a seção de feriados em `docs/misc/persistence.md` e `docs/misc/datasources.md` (tabelas, categoria ANBIMA/B3, migração e fallback); verificar que os comandos/saídas documentados correspondem aos testes e à CLI (`pytest tests/test_calendar_cli.py`).

## 2. Retenção e housekeeping dos dados brutos migrados

- [x] 2.1 Criar o módulo de política de retenção bruta com TTL padrão de 30 dias, TTL de 90 dias para M2/snapshots mensais, carimbo de verificação (`raw_cache_state` ou metadados existentes) e guardas de verificação/lock; verificar com testes unitários de TTL, verificação, arquivo modificado/corrompido e somente leitura.
- [x] 2.2 Integrar a limpeza dos `rates/*.json` após persistência verificada e adaptar `RateHistoryBridge`/leitura repository-first para operar sem bruto expirado; atualizar `tests/test_disk_cache.py`, `test_rates_import_bridge.py` e `test_rates_integration.py`; verificar que a leitura não remove arquivos e que o histórico sobrevive à remoção.
- [x] 2.3 Integrar a limpeza dos brutos de mercado, reservas, M2 e Focus (arquivos por data, snapshots e documento Focus) e ajustar `MarketRepositoryBridge` para ausência expirada; atualizar `tests/test_market_infrastructure.py`, `test_m2_infrastructure.py`, `test_reserves_infrastructure.py`, `test_market_import.py` e `test_market_repository_integration.py`; verificar cenários de bruto expirado sem recriação nem esvaziamento do SQLite.
- [x] 2.4 Integrar a limpeza dos CSVs/metadados do Tesouro e do cache normalizado BTD após hash/linhas compatíveis e TTL de graça, sempre sob lock e nunca em leitura; atualizar `tests/test_tesouro_client.py`, `test_tesouro_btd_cache.py` e `test_tesouro_import.py`; verificar que hash divergente/importação falha preservam o bruto.
- [x] 2.5 Integrar a limpeza do JSON legado de feriados após migração verificada e TTL, preservando arquivos não verificados/corrompidos; verificar com testes de calendário e de leitura somente cache.
- [x] 2.6 Atualizar a política de retenção por domínio em `docs/misc/persistence.md` e a origem/retenção em `docs/misc/datasources.md` (o que fica no SQLite, o que expira e recuperação por backup); verificar que a documentação descreve os mesmos prazos e regras cobertos pelos testes.

## 3. Artefatos derivados e housekeeping de testes legados

- [x] 3.1 Remover do caminho padrão os caches/snapshots analíticos legados do Tesouro (`TesouroAnalyticsCache`, `TesouroSeriesCache` e o adaptador legado de pré-cálculo), preservando `RepositoryTesouroSeriesProvider` e `TesouroRepositoryPrecompute`; verificar com `pytest tests/test_tesouro_loader_repository.py` e testes de séries do repositório.
- [x] 3.2 Remover/adaptar os testes legados listados (`test_tesouro_analytics_cache.py`, `test_tesouro_series_cache.py`, `test_tesouro_btd_invalidation.py`, `test_tesouro_precompute.py` e casos de snapshots em `test_tesouro_loaders.py`/`test_tesouro_loader_repository.py`), mantendo contratos repository-first; verificar com `pytest tests/test_tesouro_loaders.py tests/test_tesouro_loader_repository.py tests/test_tesouro_series_repository.py tests/test_ui_test_budget.py`.
- [x] 3.3 Executar o benchmark dos payloads de mercado, reservas e M2 no caminho com artefato versus repository-only em cópia temporária dos dados, registrando equivalência e tempos; verificar que os números e o critério do design (`<= 10%` ou `<= 100 ms` de regressão) estão registrados.
- [x] 3.4 Remover os artefatos derivados de mercado/reservas/M2 quando o critério de 3.3 for atendido; se algum não atender, mantê-lo e registrar a justificativa em `docs/misc/persistence.md`; atualizar `tests/test_market_presentation.py`, `test_m2_controller.py`, `test_reserves_presentation.py`, `test_market_infrastructure.py`, `test_reserves_infrastructure.py` e testes de fábrica afetados; verificar com os testes de apresentação/infraestrutura e um cenário de payload sem artefato.
- [x] 3.5 Atualizar `docs/misc/persistence.md` e a documentação de arquitetura/testes sobre os derivados removidos ou mantidos; verificar que README/CONTRIBUTING não contradizem a política final.

## 4. Performance e índices

- [x] 4.1 Reescrever as consultas de `tesouro_repository_queries.py` e `market_repository_queries.py` com filtros opcionais usando variantes SQL estáticas que permitam range scan, sem alterar resultados ou validação; verificar com testes existentes de repositório e `EXPLAIN QUERY PLAN` registrado para intervalo de datas.
- [x] 4.2 Implementar leitura de último registro por `ORDER BY ... LIMIT 1`/`MAX` em `latest_observation` e nas leituras de última data do mercado, preservando o desempate por fonte; verificar com testes de repositório/integração e um teste que confirme que o histórico completo não é retornado.
- [x] 4.3 Otimizar assinaturas de cache bruto para não percorrer todos os arquivos em leituras repetidas e evitar parse redundante de CSV/JSON quando hash e registros já coincidem no SQLite, medindo conexões/roundtrips dos payloads; atualizar `test_market_repository_integration.py`, `test_rates_import_bridge.py` e `test_tesouro_loader_repository.py`; verificar que alterações reais no bruto continuam detectadas.
- [x] 4.4 Medir as sub-abas do Tesouro (estoque, demanda, fluxo, visão geral) em cold/warm antes/depois das correções; se o custo dominante for agregação em Python, avaliar agregação SQL com `SUM` inteiro escalado somente com teste de equivalência decimal exata; verificar que os resultados permanecem idênticos e registrar a decisão.
- [x] 4.5 Executar a matriz de benchmark do design em cópia temporária (inicialização, SELIC Pré, Tesouro, mercado, reservas, M2, atualização/importação, memória, tamanho do banco/WAL/backups); registrar os números em `docs/misc/persistence.md` e verificar que não há regressão funcional.
- [x] 4.6 Avaliar os índices candidatos (`market_observations` por `source_key` isolado, `b3_selic_rates` por `day_252`/`day_360`, `focus_expectations`) à luz da medição; não criar índices sem consumidor real/ganho comprovado, e se algum for aprovado, adicioná-lo em migração append-only com testes de consulta e `EXPLAIN QUERY PLAN`; verificar `pytest tests/test_persistence_migrations.py tests/test_market_repository.py tests/test_rates_repository.py`.

## 5. Integração, backup, concorrência e documentação final

- [x] 5.1 Estender os testes de integração de persistência com um banco contendo Tesouro, mercado/Focus, reservas, M2, taxas SELIC Pré e feriados, cobrindo backup em WAL, restauração, corrupção detectada, rollback e leitura/escrita concorrente, inclusive com bruto expirado; verificar com `pytest tests/test_persistence_backup.py tests/test_persistence_concurrency.py tests/test_persistence_integration.py`.
- [x] 5.2 Atualizar `README.md`, `CONTRIBUTING.md`, `docs/misc/persistence.md` e `docs/misc/datasources.md` com estrutura de diretórios, o que fica no SQLite e em arquivos, política de retenção/TTL, backup, restauração, migrações, recuperação, testes e desenvolvimento local; verificar que os comandos e caminhos documentados existem e correspondem ao código.
- [x] 5.3 Executar a validação final do protocolo de mudança: `make lint`, `make complexity`, a suíte completa `make test` (mudança toca contratos compartilhados), `openspec validate sqlite-consolidation --json` e um smoke manual opcional das abas Feriados/Mercado/Reservas/Monetário/Tesouro usando cópia temporária dos caches; verificar que tudo passa sem aumentar o orçamento de testes UI.

## Workflow follow-up

- Abrir a pull request a partir da branch de trabalho e obter aprovação antes do merge.
- Fazer Squash and Merge; após o merge, arquivar o change conforme o fluxo do projeto.
