# Proposal

## Why

A sub-aba `Apetite do mercado` exibia dados somente até `2026-10-30`, embora
houvesse vendas e recompras persistidas até `2026-12-18`: o carregamento
repository-first usava o snapshot de estoque (`2026-10`) como referência mesmo
para a sub-aba de apetite. Além disso, a primeira exibição de qualquer sub-aba
do Tesouro Direto disparava o carregamento completo do repositório na thread da
UI (~17 s no perfil real), lia todas as origens e décadas de registros antes de
aplicar a retenção de três anos, e construía os três snapshots mesmo quando a
sub-aba precisava de apenas um ou dois.

## What Changes

- Corrigir a âncora de data da sub-aba `Apetite do mercado` para usar a maior
  data de vendas/demanda (`demanda`), mantendo `Estoque` ancorado no último mês
  de estoque e `Visão geral` ancorada no estoque para preservar a comparação
  mensal.
- Tornar a verificação de disponibilidade das sub-abas baseada apenas em
  metadados, sem executar o carregamento pesado na thread da UI.
- Carregar seletivamente apenas as origens necessárias a cada sub-aba
  (`Estoque`: inventário; `Apetite`: vendas e recompras; `Visão geral`: estoque e
  vendas) e reutilizar snapshots em cache por hash de origem entre sub-abas.
- Aplicar a janela de retenção de três anos já nas consultas ao repositório,
  usando `last_data_date` dos metadados como limite, com fallback sem filtro
  quando a metadata não estiver disponível.
- Reduzir o custo de decodificação escalada e de classificação/normalização de
  títulos com conversão decimal mais rápida e cache LRU puro, preservando a
  exatidão e a equivalência das séries.
- Adicionar testes de regressão para a âncora do Apetite, disponibilidade sem
  leitura de linhas, carregamento seletivo/cache por hash e equivalência das
  séries.
- Cachear os registros brutos de vendas no provider durante a sessão entre
  sub-abas e revisar o duplo `sorted` em `read_resgates`, mantendo a avaliação
  de memoização/persistência dos snapshots analíticos registrada no design com
  decisão de não persistir novas fontes paralelas nesta change.

## Capabilities

### New Capabilities

- Nenhuma.

### Modified Capabilities

- `tesouro-analise-gui`: âncora da sub-aba `Apetite do mercado` baseada na maior
  data de vendas e verificação de disponibilidade/carregamento inicial sem
  trabalho pesado na thread da UI.
- `tesouro-analise`: carregamento seletivo por sub-aba, cache de snapshots por
  hash de origem e filtragem da janela de três anos nas consultas ao
  repositório, preservando equivalência das séries.

## Impact

- Código:
  - `src/b3_selic_pre/presentation/tesouro_series_loader.py`
  - `src/b3_selic_pre/application/tesouro/_series_repository.py`
  - `src/b3_selic_pre/application/tesouro/_series_repository_sources.py`
  - `src/b3_selic_pre/application/tesouro/_taxonomia.py`
  - `src/b3_selic_pre/application/tesouro/_parsing.py`
  - `src/b3_selic_pre/infrastructure/persistence/decimal_codec.py`
  - `src/b3_selic_pre/infrastructure/persistence/repositories/tesouro_repository_queries.py`
- Testes:
  - `tests/test_tesouro_series_repository.py`
  - `tests/test_tesouro_repository.py`
  - `tests/test_tesouro_loader_repository.py`
  - `tests/test_tesouro_loaders.py`
  - `tests/test_decimal_codec.py`
- Sem novas dependências, sem alteração de schema SQLite e sem mudança de
  formato de saída, labels ou regras financeiras.
- Validação executada: `make lint`, `make complexity` e `make test`
  (1917 testes, cobertura 91,90%).
