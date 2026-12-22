# Design

## Context

Ver `proposal.md` para motivação e `specs/` para os contratos. A fundação
`sqlite-persistence-foundation` e a migração do Tesouro
(`sqlite-tesouro-migration`) estão concluídas e arquivadas: a migration 1 cria o
schema do Tesouro; `application/{market,reserves,m2}/ports.py` têm portas-stub;
`build_market_services`, `build_reserves_services` e `build_m2_services` já
aceitam `repository=`; `MARKET_SERIES_SCALES` registra `usd_brl` (4),
`gold_brl_g` (4), `reserves_usd` (2) e `m2` (2).

Os caches de mercado atuais são lidos diretamente pela apresentação:

- por data: `market/raw/<fonte>/<AAAA-MM-DD>.json` (`bcb_sgs_1`, `b3_bdi`,
  `dol_front`, `yahoo_gc_f`, `ouro_derivado`);
- snapshot normalizado: `market/raw/<fonte>/snapshot.json` (`bcb_sgs_13621`,
  `bcb_sgs_27810`, `bcb_sgs_27842`);
- documento: `market/raw/bcb_focus/focus.json`;
- derivados: `MarketPrecomputeCache` (manifesto, `derived/`, `precomputed/`),
  incluindo namespaces `m2` e `reservas`.

Profiling read-only do cache local real (2026-12-22):

| Fonte | Pontos | Intervalo | Casas observadas | Observação |
| --- | --- | --- | --- | --- |
| `bcb_sgs_1` | 310 | 2025-09-25..2026-12-21 | 4 no máximo | 4,8973..5,9708 BRL/USD |
| `yahoo_gc_f` | 541 | 2024-10-30..2026-12-22 | até 12 | ruído de float32 (ex.: 2800.800048828125) |
| `ouro_derivado` | 314 | 2025-09-25..2026-12-22 | até 13 | saída de cálculo em float |
| `bcb_sgs_13621` | 754 | 2023-12-18..2026-12-17 | 0 | inteiros, US$ milhões |
| `bcb_sgs_27810` | 143 | 2014-12..2026-10 | 0 | milhares de R$ |
| `bcb_sgs_27842` | 142 | 2014-12..2026-09 | 0 | subconjunto de 27810 |
| `bcb_focus` | 5 anos | 2026..2030 | até 4 | payload sem data de publicação nem indicador |

Consequências do profiling:

- `bcb_sgs_27810` e `bcb_sgs_27842` divergem em todas as 142 datas
  coincidentes; 27842 não tem nenhuma data exclusiva. Guardar apenas a linha
  efetiva descartaria 142 observações reais e impediria reconstrução fiel.
- `xau_usd` e `dol_front` não têm entrada em `MARKET_SERIES_SCALES`; a escala 4
  registrada para `gold_brl_g` não acomoda o resultado derivado de 13 casas.
- `b3_bdi` e `dol_front` não têm cache local nesta máquina (somente fixtures);
  suas escalas precisam ser confirmadas por profiling da fonte/fixtures.
- O parser Focus descarta `Data`, `Indicador` e a origem da linha; o documento
  bruto legado também não os contém.

## Goals / Non-Goals

**Goals:**
- Catálogo uniforme de séries lógicas e observações por fonte em SQLite, com
  precisão decimal exata e proveniência completa.
- Importação incremental idempotente do cache bruto, sem rede, e reconstrução
  do repositório a partir do bruto, preservando o cache como auditoria.
- Leitura repository-first para câmbio/ouro, reservas e M2, mantendo regras de
  seleção, derivação, fallback e defasagem existentes e equivalência de saídas.
- Expectativas Focus em modelo próprio, distinguindo publicação de referência.
- Falha de persistência separada de falha de fonte, transações curtas e
  concorrência segura.

**Non-Goals:**
- Remover caches brutos ou artefatos derivados (`sqlite-consolidation`).
- Migrar feriados ou SELIC Pré.
- Alterar fontes, URLs, regras de aquisição, janelas, fórmulas, TTLs ou
  retenção de arquivos.
- Trocar cálculos existentes de `float` para `Decimal` em analytics/forecast;
  persistir valores derivados; aplicar pruning automático no SQLite.

## Decisions

### D1. Schema normalizado e identidade (migration 2, aditiva)
Adicionar migration 2 append-only em `DEFAULT_MIGRATIONS` criando:

- `market_series(series_id TEXT PRIMARY KEY, name TEXT NOT NULL,
  description TEXT, unit TEXT NOT NULL, primary_source TEXT,
  alternative_source TEXT, periodicity TEXT NOT NULL,
  interpretation_rules TEXT, method TEXT NOT NULL, scale INTEGER NOT NULL
  CHECK (scale >= 0))`.
- `market_observations(series_id TEXT NOT NULL REFERENCES market_series,
  reference_date TEXT NOT NULL, source_key TEXT NOT NULL,
  value_scaled INTEGER NOT NULL, unit TEXT NOT NULL, method TEXT NOT NULL,
  fetched_at TEXT NOT NULL, imported_at TEXT NOT NULL,
  PRIMARY KEY (series_id, reference_date, source_key))`.
  A ordem da PK atende consultas por série e intervalo de datas sem índice
  extra; não criar índices especulativos.
- `focus_expectations(indicator TEXT NOT NULL, reference_year INTEGER NOT NULL,
  publication_date TEXT NOT NULL DEFAULT '', statistic TEXT NOT NULL,
  source_key TEXT NOT NULL, value_text TEXT NOT NULL, fetched_at TEXT NOT NULL,
  imported_at TEXT NOT NULL,
  PRIMARY KEY (indicator, reference_year, statistic, source_key,
  publication_date))`.
  `publication_date = ''` representa publicação desconhecida (legado);
  string evita a semântica de `NULL` distinto em chaves únicas do SQLite.
- `market_import_state(source_key TEXT PRIMARY KEY, content_hash TEXT NOT NULL,
  imported_at TEXT NOT NULL, last_reference_date TEXT)`.

`source_key` corresponde ao diretório/fonte do cache bruto (`bcb_sgs_1`,
`b3_bdi`, `dol_front`, `yahoo_gc_f`, `bcb_sgs_13621`, `bcb_sgs_27810`,
`bcb_sgs_27842`, `bcb_focus`) e o catálogo registra relações
primária/alternativa. Séries lógicas: `usd_brl`, `dol_front`, `xau_usd`,
`gold_brl_g`, `reserves_usd`, `m2`.

Guardar uma linha por `(série, data, fonte)` preserva fontes alternativas,
revisões por upsert (valor e `fetched_at` mais recentes) e permite recomputar a
fonte efetiva na leitura: M2 por data com 27810 prevalecendo; USD usando BCB
SGS 1 se houver pontos na janela, senão B3; DOL separado; ouro derivado das
entradas persistidas. Alternativa rejeitada: uma linha por data efetiva, que
perderia o fallback do M2 e misturaria proveniências.

### D2. Escalas, decimais e fronteira de float
Revisar `MARKET_SERIES_SCALES` com base no profiling: `usd_brl = 4`,
`reserves_usd = 2`, `m2 = 2`, `xau_usd = 12` (preserva o literal JSON real),
`dol_front = 7` (previsão inicial: preço da B3 com 4 casas dividido por 1000;
confirmar por profiling da fonte/fixtures antes de habilitar a importação).
`gold_brl_g` permanece apenas como metadado de catálogo (não há observações
derivadas persistidas).

`value_scaled` usa a escala da série registrada no catálogo e é convertido pelo
codec central (`to_scaled`/`from_scaled`), rejeitando não finitos, excesso de
escala e overflow int64. A importação do cache bruto usa
`json.loads(..., parse_float=Decimal)` para recuperar o literal sem passar por
`float`. Valores vindos de adaptadores em memória (`MarketQuote.valor: float`)
cruzam a persistência por `Decimal(str(valor))` na fronteira da infraestrutura,
com validação de escala; os cálculos existentes continuam em `float` para
preservar resultados. Alternativa rejeitada: mudar `MarketQuote` para `Decimal`
agora (muda analytics/forecast nesta fase) ou persistir `REAL` (proibido para
valor financeiro).

### D3. Ouro derivado e defasagem calculados na leitura
`gold_brl_g` não recebe observações: a leitura obtém `xau_usd` (Yahoo) e
`usd_brl` (BCB/B3) do repositório e deriva R$/g pelas funções puras existentes,
preservando `metodo = derivado` e as fontes de entrada. `cache_defasado` é
calculado na leitura a partir do último valor válido e da idade
(`extraido_em`/`fetched_at`), como `stale_gold` já faz; nunca é gravado como
observação. Alternativa rejeitada: persistir `ouro_derivado` com 13 casas de
ruído de float e registrar pontos defasados como dados de fonte.

### D4. Expectativas Focus com publicação distinta
Persistir Focus em `focus_expectations`, uma linha por estatística
(`mediana`, `minimo`, `maximo`), com `publication_date`, `reference_year`,
`indicator`, `source_key`, `fetched_at` e valor textual canônico (precisão
variável). A aquisição atual (última linha por ano do indicador Câmbio) é
mantida, sem ampliar consultas ou regras de rede: cada ano capturado carrega
sua data de publicação e indicador. O documento bruto `focus.json` evolui para
v2 incluindo esses metadados; o formato legado continua legível e importa com
`publication_date = ''`, sem inferir publicação de `cached_at`.

A consulta reconstrói as expectativas atuais escolhendo a publicação mais
recente por ano/estatística, mantendo o cenário Focus existente. Alternativa
rejeitada: histórico completo de todas as publicações Focus (exigiria ampliar a
aquisição, fora de escopo).

### D5. Catálogo e metadados
O catálogo de séries é uma estrutura pura em `application/market/catalog.py`
(sem I/O e sem SQL), única fonte de verdade para ids, unidades, fontes,
periodicidade, regras, método e escala, reutilizada por reservas e M2. O
repositório faz upsert idempotente das linhas em `market_series` ao garantir o
schema e valida `source_key`/escala contra o catálogo antes de gravar. A
migration contém apenas DDL; adicionar uma série futura exige somente atualizar
o catálogo, sem nova migração. Alternativa rejeitada: `INSERT`s de catálogo na
migration (duplicaria a fonte de verdade e exigiria migração para cada ajuste).

### D6. Importação incremental, hash e reconstrução
Cada fonte bruta tem um importador idempotente:

- arquivos por data: lê os JSONs válidos da fonte (sem alterar arquivos),
  calcula decimais exatos e faz upsert das observações;
- snapshots: usa `points` com `parse_float=Decimal` e o hash canônico já
  presente quando disponível;
- Focus: lê o documento v1/v2 e faz upsert em `focus_expectations`.

O hash de conteúdo consolidado por fonte (calculado dos payloads/hashes
relevantes) é comparado com `market_import_state.content_hash`; se igual, a
fonte não é reimportada. Se o banco está vazio/sem estado ou o hash diverge,
importa na mesma transação curta por fonte, preservando observações históricas
(upsert não apaga datas ausentes). A importação não acessa a rede e não escreve
no diretório de cache; dados ausentes nunca viram zero. Alternativa rejeitada:
reaproveitar `source_metadata` (CHECK restrito às chaves do Tesouro).

### D7. Portas, repositório e integração repository-first
Expandir as portas em `application/{market,reserves,m2}/ports.py` com DTOs e
métodos de leitura por janela/data e gravação/importação; `SqliteMarketRepository`
em `infrastructure/persistence/repositories/` implementa SQL estático e
parametrizado, codec decimal e operações transacionais, sem SQL em
`application`/`domain`.

Caminho de leitura: apresentação/CLI/MCP consultam o repositório; se o estado de
importação estiver ausente/desatualizado e houver cache bruto, o adaptador
importa do bruto (sem rede) e lê do repositório; se não houver repositório nem
bruto, mantém o estado vazio/orientação de atualização como hoje. As regras
existentes são preservadas na leitura: seleção híbrida de USD, merge M2 com
primária prevalecendo, derivação de ouro, regimes/indicadores, janelas e
`cache_defasado`.

Caminho de escrita: após baixar/validar e gravar o cache bruto, o refresh
importa as observações em transação curta; falha de gravação é
`PersistenceError` e não rebaixa o resultado da aquisição nem apaga o bruto. As
fábricas `build_market_services`, `build_reserves_services` e
`build_m2_services` passam a montar `SqliteMarketRepository` por padrão (banco
lazy, sem inicializar até o uso), mantendo `repository=` para injeção em
testes; os composition roots continuam usando as fábricas. Artefatos de
pré-cálculo (`MarketPrecomputeCache`) permanecem gravados e lidos como hoje
nesta fase.

### D8. Erros, atomicidade, concorrência e histórico
Ordem: `ActionLock` → transação curta (BEGIN IMMEDIATE) → liberar transação →
liberar lock; nunca manter transação durante download/parse. Leitores em WAL;
escritores serializados; rollback em falha preserva dados anteriores e o cache
bruto. `PersistenceError` permanece distinto de `CommunicationError` e erros de
fonte. O repositório guarda o histórico normalizado completo importado, sem
exclusão automática nesta fase; o housekeeping atual dos arquivos (3 anos para
mercado/reservas, 12 anos para M2) e a retenção de 12 anos do M2 permanecem
inalterados. Alternativa rejeitada: aplicar pruning do cache no SQLite agora
(antecipa a política de retenção da consolidação).

### D9. Documentação e validação
Atualizar `docs/misc/persistence.md` (schema, catálogo, escalas, Focus,
importação/rebuild, identificadores) e `docs/misc/datasources.md` (o que
permanece em cache bruto e o que é consultado no SQLite). Testes headless de
equivalência entre saídas legadas e repository-first, importação/rebuild/hash,
round-trip decimal e escalas, Focus com publicação/legado, falha de persistência
preservando bruto, leitura somente cache sem tocar arquivos, concorrência e
guardas de arquitetura. `make lint`, `make complexity` e suíte completa
(mudança compartilhada em portas, fábricas e apresentação).

## Risks / Trade-offs

- [Adaptadores atuais produzem `float`; persistência de valores ao vivo é exata
  apenas até `Decimal(str(float))`] → importação do cache bruto usa
  `parse_float=Decimal`; validação de escala rejeita perdas; documentado como
  limite herdado e os cálculos/forecasts permanecem equivalentes.
- [Revisar escalas registradas na fundação (`xau_usd` 12, `dol_front` 7,
  `gold_brl_g` só catálogo)] → profiling documentado e testes de codec/validação
  atualizados; escala é metadado do catálogo, ajustável sem nova migration.
- [Mudança no parser/documento Focus legado] → leitura compatível com v1,
  `publication_date = ''` para desconhecida, testes de idempotência e seleção da
  publicação mais recente; aquisição não muda.
- [Banco cresce além da retenção dos arquivos] → pruning fica para
  `sqlite-consolidation`; consultas trabalham por janela e armazenamento é
  pequeno (milhares de pontos).
- [Leitura somente cache pode criar/migrar o banco ao reconstruir do bruto] →
  banco fica no diretório de dados, arquivos de cache não são tocados e não há
  rede; documentado e coberto por teste.
- [Derivação de ouro a partir de entradas persistidas pode diferir de
  `ouro_derivado` legado em bordas de janela] → testes de equivalência com os
  dados reais/fixtures e preservação da regra de seleção USD/`_usd_on_or_before`.
- [Falha de persistência durante refresh] → `PersistenceError` isolado, bruto
  preservado, dados anteriores intactos; UI/CLI reporta a falha.

## Migration Plan

- Migration 2 é aditiva e não destrutiva; bancos existentes só ganham tabelas
  novas e são migrados de forma lazy na primeira operação de persistência de
  mercado. Nenhum arquivo de cache é migrado ou removido.
- Ordem de implementação: catálogo e escalas → migration 2 e repositório →
  importação/rebuild a partir do bruto → portas/adaptador e fábricas →
  integração de leitura na apresentação/CLI/MCP → metadados Focus e documento
  v2 → testes de equivalência/erro/concorrência e documentação.
- Rollback: reverter o código de integração restaura o caminho baseado em
  arquivos; o cache bruto permanece íntegro. As tabelas da migration 2 são
  inertes se não houver leitura por repositório; remoção física exigiria
  migration destrutiva explícita fora deste escopo.
- Validação: `make lint`, `make complexity`, testes diretamente relacionados e
  suíte completa (contratos compartilhados, fábricas, composição e
  apresentação); smoke manual na GUI (Dólar e Ouro, Reservas, Monetário) sem
  rede após popular o repositório.

## Open Questions

- Escala final de `dol_front` será confirmada por profiling da fonte/fixtures
  antes de habilitar a importação dessa fonte; como a escala é metadado do
  catálogo, a confirmação não exige nova migration nem altera os demais
  contratos.
