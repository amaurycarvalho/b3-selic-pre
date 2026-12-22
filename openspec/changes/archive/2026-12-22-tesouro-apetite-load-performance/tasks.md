# Tasks

## 1. Correção da âncora do Apetite do mercado

- [x] 1.1 Corrigir `_repository_data` em `presentation/tesouro_series_loader.py` para usar o snapshot solicitado pela sub-aba (`names[0]`) como referência de `latest_data_date`, mantendo `Estoque` e `Visão geral` ancorados no estoque; verificar com teste de que `Apetite` usa a maior data de vendas (`2026-12-18`) enquanto `Estoque`/`Visão geral` mantêm o último mês de estoque (`2026-10`).
- [x] 1.2 Adicionar testes headless garantindo que a statusbar, a janela e a evolução de `Apetite do mercado` avançam até a maior data de vendas e que as demais sub-abas preservam sua âncora; verificar com `tests/test_tesouro_loader_repository.py` e `tests/test_tesouro_analise_controller.py`.

## 2. Disponibilidade e carregamento seletivo

- [x] 2.1 Implementar `RepositoryTesouroSeriesProvider.available(names)` baseado apenas em metadados e usá-lo em `series_available`/`cache_available`, removendo o carregamento pesado da thread da UI em `TesouroSubTab.on_show`; verificar com teste que a verificação não chama `read_sales`, `read_resgates` ou `read_inventory_*` e com benchmark de disponibilidade.
- [x] 2.2 Implementar `load_for(names)` com carregamento seletivo por origem (estoque apenas inventário; apetite vendas+recompras; visão geral estoque+vendas), compartilhando vendas entre demanda/fluxo e cacheando snapshots pelo hash das fontes; verificar com testes de chamadas por sub-aba, cache em segunda leitura e invalidação por mudança de hash.
- [x] 2.3 Extrair a seleção de fontes/janelas e builders para `_series_repository_sources.py`, mantendo `load()` compatível e a equivalência exata com os builders legados; verificar com `tests/test_tesouro_series_repository.py` e `make complexity`.
- [x] 2.4 Filtrar as consultas ao repositório pela janela de retenção de três anos usando `last_data_date` dos metadados, com fallback sem filtro quando ausente/inválido; verificar com testes de `inicio` esperado e equivalência dos snapshots.

## 3. Custo de decodificação e classificação

- [x] 3.1 Otimizar `from_scaled` em `infrastructure/persistence/decimal_codec.py` com `Decimal.scaleb` em contexto de precisão suficiente, preservando validação de escala/int64 e exatidão; verificar com `tests/test_decimal_codec.py` e benchmark de leitura.
- [x] 3.2 Adicionar cache LRU em `classificar_familia` e `normalizar_texto` (funções puras) e verificar a redução do custo de construção dos snapshots sem alterar taxonomia/resultados; verificar com testes de séries e benchmark de `build_demanda_snapshot`/`build_fluxo_snapshot`.

## 4. Verificação integrada

- [x] 4.1 Executar `make lint`, `make complexity` e `make test` (justificando a suíte completa pelas mudanças compartilhadas em codec decimal e taxonomia); verificar que todos passam sem aumentar o orçamento de testes de UI e registrar a cobertura.
- [x] 4.2 Registrar no design os benchmarks antes/depois e as oportunidades adicionais não implementadas; verificar que `openspec validate tesouro-apetite-load-performance` passa.

## 5. Oportunidades adicionais

- [x] 5.1 Cachear os registros brutos de vendas no provider durante a sessão para evitar reler vendas ao alternar de `Visão geral` para `Apetite`; verificar com teste de chamadas únicas e benchmark da troca de sub-aba.
- [x] 5.2 Revisar o duplo `sorted` de `SqliteTesouroRepository.read_resgates`, buscando ordenação única/SQL mantendo a ordenação determinística e os filtros atuais; verificar com testes de ordenação e benchmark de `read_redemptions`.
- [x] 5.3 Avaliar memoização/persistência dos snapshots analíticos (por exemplo, cache em SQLite ou em processo de longa duração) caso a primeira carga de `Apetite` (~5,5 s no perfil real) continue relevante, sem criar snapshots JSON paralelos; verificar com medição e decisão registrada.

## Workflow follow-up

- Abrir pull request com título Conventional Commits (`perf(tesouro): ...` ou `fix(tesouro): ...`) e creditar o agente com `Assisted-by: opencode`.
- Após revisão e Squash and Merge, arquivar a change e sincronizar as specs principais.
