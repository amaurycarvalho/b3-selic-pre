# Design

## Context

Ver `proposal.md` — Why. O estado atual já tem SQLite normalizado para Tesouro
Direto, séries de mercado/Focus, reservas, M2 e histórico SELIC Pré, mas ainda
mantém:

- feriados apenas em `calendar/holidays/{ano}.json`, sem categoria por linha
  (os recessos B3 são injetados no parser junto aos feriados ANBIMA);
- caches derivados de mercado/reservas/M2 em `derived/` e `precomputed/`;
- módulos e testes legados de snapshots analíticos do Tesouro sem uso no
  caminho padrão da GUI/CLI;
- arquivos brutos de longa duração, com regras de limpeza inconsistentes e
  baseadas na data do dado, não na persistência verificada;
- consultas com predicados `(? IS NULL OR ...)` que impedem range scan e
  leituras de “último registro” que carregam a série inteira;
- assinaturas de cache bruto recalculadas percorrendo todos os arquivos em cada
  leitura.

A arquitetura em camadas (`domain`, `application`, `infrastructure`,
`presentation`) e o codec decimal escalado continuam sendo restrições
obrigatórias.

## Goals / Non-Goals

**Goals:**
- Persistir feriados no SQLite preservando TTL por recência, cache negativo,
  fallback, housekeeping de três anos e origem ANBIMA/B3 por linha.
- Definir e implementar retenção explícita por domínio, com TTL de graça para
  dados brutos já verificados no SQLite.
- Remover ou manter com justificativa os artefatos derivados redundantes.
- Medir desempenho e melhorar consultas/índices sem alterar regras financeiras
  nem formatos observáveis.
- Validar backup/restauração/concorrência com todos os domínios migrados e
  atualizar a documentação.

**Non-Goals:**
- Alterar fontes externas, fórmulas financeiras ou a retenção histórica
  normalizada.
- Substituir SQLite por ORM/servidor ou adicionar dependências.
- Manter o cache bruto indefinidamente como fonte de reconstrução após o TTL.
- Criar um sistema de backup agendado; a aplicação continua expondo a API de
  backup/restauração existente.

## Decisions

### 1. Esquema de feriados em SQLite

Criar, em nova migração append-only (versão 4):

```text
holiday_years
  year INTEGER PRIMARY KEY
  source TEXT NOT NULL
  source_url TEXT NOT NULL DEFAULT ''
  fetched_at TEXT NOT NULL DEFAULT ''
  ttl_seconds INTEGER
  published INTEGER NOT NULL CHECK (published IN (0, 1))

holidays
  date TEXT PRIMARY KEY
  year INTEGER NOT NULL REFERENCES holiday_years(year) ON DELETE CASCADE
  name TEXT NOT NULL
  category TEXT NOT NULL CHECK (category IN ('ANBIMA', 'B3'))

CREATE INDEX idx_holidays_year ON holidays(year);
```

`holiday_years` representa metadados anuais e o marcador negativo de ano futuro
não publicado. `holidays` guarda as linhas; a PK por data atende consulta de um
dia e o índice por ano atende listagem/leitura do ano. A categoria por linha
resolve a ambiguidade atual dos recessos B3.

Alternativa considerada: uma única tabela `holidays` com todos os metadados
repetidos por linha. Rejeitada porque não representa ano publicado sem feriados,
cache negativo nem TTL sem colunas/linhas artificiais.

O parser continua obtendo a página da ANBIMA e injetando os dois recessos
conhecidos (24/12 e 31/12), mas passa a marcá-los como `B3`. Saídas de
listagem/exportação usam a categoria por item. A migração do JSON legado importa
anos válidos sem alterar os arquivos e infere os recessos B3 conhecidos; o
restante fica como `ANBIMA`. `HolidayRepository` em
`infrastructure/calendar/` recebe adaptador SQLite implementando a porta já
existente.

### 2. TTL de graça e limpeza de dados brutos

O SQLite é a fonte durável; o bruto é auditoria/fallback/reconstrução temporária.
A limpeza só pode ocorrer quando:

1. a persistência foi verificada (hash/contagem/linhas presentes no SQLite);
2. o TTL de graça venceu, contado da verificação: 30 dias por padrão; 90 dias
   para M2 e snapshots mensais;
3. o lock do domínio foi obtido;
4. o arquivo não mudou desde a verificação, não está corrompido e segue o
   padrão do domínio.

O carimbo de verificação usa os metadados já existentes quando confiáveis
(`source_metadata.imported_at`, `market_import_state.imported_at`, `fetched_at`)
e uma tabela pequena de apoio (`raw_cache_state(domain, key, verified_at,
verified_hash)`) nos domínios sem timestamp confiável ou por arquivo (taxas,
calendário, quando necessário). A alternativa de calcular TTL pela data do dado
foi rejeitada porque apagaria arquivos históricos recém-migrados.

Domínios e TTL:

| Domínio | Arquivo bruto | TTL de graça |
| --- | --- | --- |
| SELIC Pré | `rates/*.json` | 30 dias pós-verificação |
| Mercado/reservas | `market/raw/<fonte>/<data>.json` | 30 dias pós-verificação |
| Mercado/reservas | `market/raw/*/snapshot.json` | 30 dias pós-atualização verificada |
| M2 | `market/raw/*/snapshot.json` | 90 dias pós-atualização verificada |
| Focus | `market/raw/bcb_focus/focus.json` | 30 dias pós-importação verificada |
| Tesouro/BTD | CSVs, metadados, `estoque-btd.json` | 30 dias pós-importação verificada |
| Calendário | `calendar/holidays/*.json` | 30 dias pós-migração verificada |

As pontes `MarketRepositoryBridge` e `RateHistoryBridge` passam a tratar
“bruto ausente por expiração” como estado normal: o SQLite permanece a fonte,
não há esvaziamento do repositório, não há reimportação de diretório vazio e
leituras somente cache não acessam a rede.

A ausência de backup não bloqueia a limpeza, para não acoplar o housekeeping a
uma operação não agendada; por outro lado, a documentação e os testes de
backup/restauração deixam explícito que, após o TTL, a recuperação depende do
SQLite/backup. O plano de migração inclui validar backup/restauração antes de
habilitar limpeza destrutiva em instalação existente.

### 3. Revisão dos artefatos derivados

Inventário:

- **Remover do caminho padrão e da suíte:** caches/snapshots analíticos legados
  do Tesouro (`TesouroAnalyticsCache`, `TesouroSeriesCache` e o caminho legado de
  `TesouroPrecompute`). O launch da GUI já usa `RepositoryTesouroSeriesProvider`
  e `TesouroRepositoryPrecompute`; os módulos legados só permanecem para testes.
- **Medir e decidir:** `MarketPrecomputeCache` (`derived/`, `precomputed/`) para
  mercado, reservas e M2. O payload será construído a partir do repositório
  quando a equivalência e o desempenho forem comprovados. Critério: mesmos
  valores/formatos e regressão de carga da aba não relevante (alvo:
  `<= 10%` ou `<= 100 ms` de acréscimo no carregamento típico, o que for mais
  tolerável conforme a medição). Se não atender, o artefato é mantido com
  justificativa registrada em `docs/misc/persistence.md`.
- **Não usar como fonte paralela:** arquivos derivados legados remanescentes são
  ignorados e podem ser removidos após a migração verificada.

Alternativa considerada: manter todos os derivados até uma change futura.
Rejeitada porque os derivados de mercado/reservas/M2 já têm leitura repository-
first e a consolidação deve eliminar duplicações não justificadas.

### 4. Performance e índices

Ordem de atuação:

1. **Corrigir a forma das consultas antes de criar índices.** Reescrever
   consultas com filtros opcionais em `tesouro_repository_queries.py` e
   `market_repository_queries.py` usando variantes SQL estáticas por combinação
   de filtros, para que `data_liquidacao`/`mes`/`reference_date` usem faixa de
   índice (`SEARCH ... >= ? AND <= ?`). Os índices atuais
   (`idx_treasury_sales_date`, `idx_treasury_redemption*_date`,
   `idx_treasury_inventory_month(source, mes)`, PK de `market_observations`)
   permanecem; não há índice novo nessa etapa.
2. **Último registro sem histórico completo.** Implementar
   `latest_observation` e leituras equivalentes com
   `ORDER BY reference_date DESC LIMIT 1`/`MAX(reference_date)`, preservando a
   semântica de desempate por `source_key`.
3. **Reduzir custo de leitura e assinatura.** Cachear a assinatura do cache
   bruto até invalidação/escrita conhecida ou detectar mudança sem `stat` de
   todos os arquivos; evitar parse de CSV/JSON quando o hash já coincide e o
   SQLite tem os registros; reduzir conexões/roundtrips em payloads apenas se a
   medição apontar custo relevante.
4. **Tesouro:** medir carga cold/warm de estoque, demanda, fluxo e visão geral.
   `SalesWindowCache` e o cache de snapshots por hash já existem; só considerar
   agregação SQL com `SUM` inteiro escalado se o profiling mostrar que o custo
   dominante é a conversão/agregação Python, sempre com teste de equivalência
   decimal exata.
5. **Índices candidatos não criar agora:** `day_252`/`day_360` em
   `b3_selic_rates` (sem consumidor de produção), `focus_expectations` (tabela
   pequena), filtros por `source_key` isolado em `market_observations` (medir).
   Se um consumidor real surgir e a medição comprovar, adicionar em nova
   migração append-only (versão 5 ou posterior) e documentar a medição.

Protocolo de medição: copiar banco e caches para diretório temporário; medir em
processo separado antes/depois, com dados representativos locais, inicialização
frio/quente, curva/data/intervalo, evolução/amostragem, sub-abas do Tesouro,
payload de mercado, reservas, M2, atualização/importação, RSS/tracemalloc,
tamanho do banco/WAL/backups e `EXPLAIN QUERY PLAN`. Não executar medições
destrutivas sobre dados do usuário; registrar os números no design/docs/tasks de
conclusão.

### 5. Housekeeping dos testes legados

Remover ou adaptar, sem aumentar o orçamento de testes UI:

- remover `tests/test_tesouro_analytics_cache.py`,
  `tests/test_tesouro_series_cache.py`, `tests/test_tesouro_btd_invalidation.py`
  e `tests/test_tesouro_precompute.py` quando os módulos legados saírem;
- adaptar/remover casos legados de snapshots em `test_tesouro_loaders.py` e
  `test_tesouro_loader_repository.py`, mantendo os contratos repository-first;
- remover os testes de invalidação/reuso de artefatos derivados de
  mercado/reservas/M2 quando o artefato for removido (listados na proposal/tasks),
  mantendo testes de payload repository-first, seleção de fonte e housekeeping;
- substituir testes de `HolidayCache` JSON por testes do repositório SQLite,
  mantendo testes de parser/fonte com a nova categoria e um bloco de migração
  legada;
- manter `test_persistence_*`, `test_market_import.py`,
  `test_market_repository_integration.py`, `test_rates_import_bridge.py` e
  adicionar cenários de repositório populado com bruto expirado/ausente.

### 6. Backup, restauração e concorrência finais

Estender/executar os testes de persistência com uma base contendo todos os
domínios (Tesouro, mercado/Focus, reservas, M2, taxas SELIC Pré e feriados):
backup em WAL ativo, corrupção detectada, restauração com versão compatível,
rollback por falha de escrita, escritores concorrentes serializados e leitura
concorrente consistente, incluindo o cenário de cache bruto expirado.

## Risks / Trade-offs

- **Perda do bruto antes de haver backup utilizável** → verificação obrigatória
  de hash/linhas, TTL de graça, documentação explícita de recuperação por
  backup, validação de restauração na suíte; recomendação operacional de manter
  backup antes de habilitar limpeza em instalação existente.
- **Limpeza apagar arquivo que ainda está sendo escrito/lido** → executar só
  sob lock do domínio, após sucesso da escrita, ignorando arquivos alterados
  desde a verificação; nunca rodar em leitura somente cache.
- **Pontes interpretarem ausência do bruto como repositório vazio** → ajustar
  contrato das bridges e cobrir com testes de leitura repository-first sem
  cache bruto; ausência expirada é estado normal, não miss destrutivo.
- **Regressão de desempenho ao remover artefatos derivados** → benchmark
  obrigatório antes da remoção; manter artefato apenas com justificativa
  mensurável.
- **Mudança de comportamento na categoria B3 dos recessos** → documentar e
  atualizar testes de CLI/MCP/exportação para origem por item; inferir nos
  arquivos legados para não classificar anos passados errado.
- **Limpeza de testes reduzir cobertura sem perceber** → só remover testes cujo
  contrato saiu de produção; manter/realocar cenários de regra financeira,
  seleção de fonte, retenção e backup para a suíte headless.
- **Índice novo encarecer importação** → só adicionar após medição de leitura e
  escrita; migração append-only; sem índices especulativos.

## Migration Plan

1. Criar migração 4 append-only com `holiday_years`, `holidays`,
   `idx_holidays_year` e, se necessário, `raw_cache_state`; o banco existente
   mantém as migrações 1–3 e os dados atuais.
2. Implementar o repositório SQLite de feriados e migração lazy/read-only do
   JSON legado (`schema_version` válido), inferindo recessos B3 conhecidos; o
   JSON não é alterado pela importação.
3. Ajustar parser/categoria, CLI/MCP/view-model/exportação para origem por item
   e manter fallback/TTL/cache negativo no SQLite.
4. Implementar/ajustar o housekeeping de brutos por domínio com TTL e
   verificações de segurança; expor constantes/configuração e atualizar bridges
   para operar sem bruto expirado.
5. Remover os módulos/testes legados de snapshots analíticos do Tesouro; medir
   mercado/reservas/M2, remover derivados sem justificativa e atualizar a suíte.
6. Corrigir consultas (`OR` → variantes estáticas, `LIMIT 1`), medir, adicionar
   índice novo apenas se comprovado (migração 5+) e registrar números.
7. Validar backup/restauração/concorrência com todos os domínios; atualizar
   README, CONTRIBUTING, `docs/misc/persistence.md`, `docs/misc/datasources.md`
   e demais documentos operacionais.
8. Rollback: migrações são aditivas; a aplicação anterior ignora tabelas novas.
   A limpeza do bruto é irreversível para o arquivo apagado, mas o histórico
   permanece no SQLite/backup; por isso a limpeza só é habilitada após
   verificação e validação de backup.

## Open Questions

Nenhuma pergunta bloqueante; o critério de manutenção de artefato derivado e a
adição de índice são decididos pela medição registrada durante a implementação,
sem alterar as specs ou o escopo.
