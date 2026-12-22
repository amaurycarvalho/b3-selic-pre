# Design

## Context

Ver `proposal.md` para motivação e `specs/` para os contratos de comportamento.
A fundação `sqlite-persistence-foundation`, a migração do Tesouro
(`sqlite-tesouro-migration`) e a migração de mercado
(`sqlite-market-series`) estão concluídas e arquivadas: `DEFAULT_MIGRATIONS`
possui as migrations 1 e 2, o banco local está em `user_version = 2`, há
`PersistenceFactory`, codec decimal central e repositórios SQLite para Tesouro e
mercado com fábricas de composição.

O fluxo atual de taxas SELIC Pré é:

- `infrastructure/b3_client.py` seleciona `GetList` para hoje,
  `GetDownloadFile` para datas passadas com fallback `GetList`, paginação,
  completude, retry/backoff e timeout.
- `infrastructure/cached_client.py` (`CachedB3Client`) grava e lê
  `$XDG_CACHE_HOME/b3-selic-pre/rates/<AAAA-MM-DD>.json` via `DiskCache`
  (`infrastructure/disk_cache.py`). O payload v2 contém `schema_version`,
  `cached_at`, `ttl_minutes`, `complete`, `expected_count`, `source` e
  `records` (`day252`, `day360`, `rate` textual).
- `CachedReadOnlyMixin` expõe `cached_rate_dates` e `read_cached_rates` para a
  evolução. `presentation/gui/chart.py` e
  `presentation/evolution_display.py` usam esses callbacks; os módulos
  `application/evolution_*.py` são puros e recebem `dict[data, list[RateRecord]]`.
- A CLI (`presentation/cli.py`, `cli_commands.py`) usa `CachedB3Client`. O MCP
  recebe `DiskCache()` diretamente em `_run_mcp` e lê via
  `presentation/mcp/context.py` (`get`, `list_entries`, `last_cached_date`) em
  `consultar_curva`, `evolucao`, `exportar`, `listar_datas` e `data_referencia`.
- `domain/models.py` define `RateRecord(day252, day360, rate: str)`. O texto
  `rate` é usado literalmente em CSV (`formatting.py`), análise, gráficos e
  `taxa_texto` do MCP.

Profiling read-only do cache local (2026-12-22):

| Item | Observação |
| --- | --- |
| Arquivos `rates/*.json` | 126 |
| Válidos (schema 2, `complete`, `expected_count` correto) | 62 (2026-09-21..2026-12-22) |
| Legados (sem `schema_version`/`complete`) | 64 |
| Registros válidos | 17.319 (274–286 por data) |
| Origens válidas | 58 `GetDownloadFile`, 4 `GetList` |
| Casas decimais observadas | todas 2 (`12,22`..`15,53`) |
| `day252` | 1..8490; sem duplicidade de `day252`, `day360` ou do par |

Consequências imediatas:

- `FIELD_SCALE_REGISTRY["b3_selic_rates.rate"]` já está em 2 e cobre os dados
  reais; a validação existente (`validate_rate_text`) aceita até 6 casas, então
  o repositório precisa rejeitar acima da escala 2.
- `decimal_codec.to_hybrid` canonicaliza o literal com `to_text` (ponto decimal
  e sem zeros finais: `14.90` vira `"14.9"`). Isso não preserva `"13,65"` nem
  `"14,90"`, usados funcionalmente na saída. O literal original precisa ser
  armazenado e validado explicitamente.
- Os 64 arquivos legados já são misses pelo contrato de `disk-cache`; não podem
  ser ressuscitados no backfill.
- O MCP não passa pelo `CachedB3Client`; a leitura repository-first precisa
  chegar também ao `ToolContext`/Dispatcher.

## Goals / Non-Goals

**Goals:**
- Persistir o histórico SELIC Pré em SQLite com precisão exata (escalado +
  literal), origem, recência e substituição atômica por data.
- Importar apenas o histórico válido do cache bruto, de forma lazy e sem
  modificar arquivos brutos, mantendo o cache bruto como auditoria/fallback.
- Tornar a leitura repository-first em `CachedB3Client`, evolução/sampling,
  CLI, GUI e MCP, sem requisições desnecessárias e preservando saídas, rótulos,
  TTL e estados vazios/erro.
- Isolar falhas de persistência e preservar a ordem de concorrência da fundação.
- Manter a aquisição B3 (`GetList`/`GetDownloadFile`, fallback, paginação,
  completude, retry, timeout) e a política de retenção do cache bruto
  inalteradas.

**Non-Goals:**
- Remover ou reescrever o cache bruto `rates/`, alterar housekeeping ou podar o
  histórico SQLite (política de retenção fica para `sqlite-consolidation`).
- Alterar regras financeiras, janelas, estilos de amostragem, rótulos ou
  formatos de saída.
- Migrar feriados/calendário, consolidar outros caches ou mudar o health check
  do banco.
- Adicionar dependências, ORM, SQL arbitrário em GUI/CLI/MCP ou índices
  especulativos antes de medir consultas reais.

## Decisions

### D1. Schema e migration 3 (aditiva)
Adicionar migration 3 append-only em `DEFAULT_MIGRATIONS` criando:

```sql
CREATE TABLE b3_selic_rates (
  reference_date TEXT NOT NULL,          -- AAAA-MM-DD
  day_252 INTEGER NOT NULL CHECK (day_252 >= 0),
  day_360 INTEGER NOT NULL CHECK (day_360 >= 0),
  rate_scaled INTEGER NOT NULL,          -- Decimal exato, escala 2
  rate_original TEXT NOT NULL,           -- literal recebido (ex.: "13,65")
  source TEXT NOT NULL CHECK (source IN ('GetList', 'GetDownloadFile')),
  fetched_at TEXT NOT NULL,
  ttl_minutes INTEGER CHECK (ttl_minutes IS NULL OR ttl_minutes > 0),
  PRIMARY KEY (reference_date, day_252, day_360)
)
```

- Uma linha por `(data, prazo)`; unicidade pela chave natural proposta. A PK
  atende consultas por data e intervalo ordenadas por data/prazo; não criar
  índices extras para `day_252`/`day_360` nesta fase (medir em
  `sqlite-consolidation`).
- `source`, `fetched_at` e `ttl_minutes` são repetidos por linha da mesma data
  para manter o schema simples e rastreável, como previsto no proposal.
- `rate_scaled` é `INTEGER` na escala 2 (codec central); `rate_original` é o
  literal exato.
- Alternativas rejeitadas: tabela de histórico de revisões/`occurrence`
  (proposal prevê unicidade por data e prazo; reaquisição substitui a curva da
  data); tabela separada de metadados por data (mais joins sem ganho nesta
  fase); `REAL` (proibido para valor financeiro); `TEXT` só para taxa (perde
  ordenação/filtro numérico).

### D2. Taxa híbrida com literal preservado
- Na escrita: validar `rate` com `validate_rate_text` (formato/tamanho),
  normalizar a vírgula para ponto, converter para `Decimal` sem `float`, aplicar
  `to_scaled(value, scale_for("b3_selic_rates.rate"))` (escala 2), rejeitando
  não finitos, excesso de casas, overflow e inconsistências; guardar o literal
  original (`rate_original`) e o escalado (`rate_scaled`).
- Na leitura: reconstruir `RateRecord(day252, day360, rate=rate_original)`,
  ordenando por `day_252 ASC`. O escalado serve a filtros/ordenação SQL; o
  literal preserva CSV, análise, gráficos e `taxa_texto`.
- `from_hybrid`/`to_hybrid` continuam com a semântica canônica da fundação
  (usada nos testes do codec); o repositório valida a equivalência do literal
  recebido com `rate_scaled` por normalização decimal, sem alterar o codec.
- Alternativa rejeitada: armazenar apenas o texto canônico e reconstruir com
  vírgula/2 casas — perderia zeros finais/literais originais e mudaria saídas
  existentes.

### D3. Substituição atômica por data e importação do cache válido
- O fluxo de escrita valida toda a curva antes da transação: lista não vazia,
  chaves únicas, datas ISO válidas, `source` permitido, taxas válidas na escala.
  Só depois abre uma transação curta (`BEGIN IMMEDIATE`) que apaga somente
  `WHERE reference_date = ?` e insere a nova curva completa. Falha reverte tudo
  e preserva a curva anterior.
- `RateHistoryImporter` (infraestrutura) lê `rates/*.json` sem alterar arquivos
  e importa apenas entradas que passam em `is_valid_entry` (schema 2,
  `complete`, não vazio, `expected_count` correto), com `source` e `cached_at`
  válidos. Arquivos legados/incompletos/inválidos são miss e permanecem
  intactos.
- `RateHistoryBridge` faz a reconstrução lazy com o padrão de
  `MarketRepositoryBridge`: assinatura dos arquivos brutos (caminho, tamanho,
  `mtime_ns`) evita reimportar a cada leitura; sob lock dedicado de taxas
  importa as datas válidas presentes no cache. Importar não apaga datas do
  SQLite ausentes do cache bruto (histórico antigo sobrevive ao housekeeping).
  Alterações no cache para uma data existente substituem apenas aquela data.
- Alternativa rejeitada: varredura/importação na inicialização da aplicação
  (inicialização lazy já é o padrão); apagar datas não presentes no bruto
  (destruiria histórico após o housekeeping).

### D4. TTL da data corrente preservado
- `ttl_minutes` é gravado conforme o payload bruto/`CachedB3Client`; datas
  passadas ficam com `ttl_minutes IS NULL`. A expiração só se aplica à data
  corrente e replica a regra de `DiskCache`: TTL armazenado e TTL solicitado
  pelo cliente, tomando `fetched_at` como referência. `fetched_at` ausente ou
  inválido na data corrente é tratado como expirado, como hoje.
- Curvas do repositório expõem metadados (`fetched_at`, `ttl_minutes`,
  `source`) para o cliente decidir hit/miss sem perder a semântica de TTL.
  Datas passadas são válidas independentemente da idade.
- Refresh forçado (`force=True`) ignora repositório e cache bruto, busca a B3 e
  só atualiza cache + repositório com curva completa e válida; resultado
  vazio/parcial/malformado preserva o estado anterior.
- Alternativa rejeitada: TTL só no arquivo bruto (a data corrente persistida no
  SQLite ficaria congelada após o TTL); TTL para todas as datas (contradiz
  `disk-cache`).

### D5. Porta, DTOs e repositório de consultas
- Criar `application/selic_pre/ports.py` com `Protocol` e DTOs sem SQL nem
  `sqlite3`: `RateCurveSnapshot` (data, registros `RateRecord`, `source`,
  `fetched_at`, `ttl_minutes`), `RateHistoryEntry` (data, contagem, `cached_at`,
  `source`) e `RateMaturityPoint` (data, `day_252`, `day_360`, taxa, origem).
  A porta `RateHistoryRepository` expõe:
  - `read_curve(reference_date)` e `read_curves(dates)`;
  - `read_dates(inicio=None, fim=None)` e `read_entries()`;
  - `read_by_day_252(day_252, inicio=None, fim=None)` e
    `read_by_day_360(day_360, inicio=None, fim=None)`;
  - `latest_date()` e `replace_curve(...)`.
- Implementar `SqliteRateRepository(SqliteRepository)` em
  `infrastructure/persistence/repositories/rates_repository.py` com SQL
  estático/parametrizado (variações de filtro em instruções distintas, sem
  interpolação), ordenação `ORDER BY reference_date, day_252` (ou `day_252` na
  curva) e conversão pelo codec. `replace_curve` usa transação curta e valida
  tudo antes de abrir a transação.
- `application`/`domain` não conhecem SQL nem `sqlite3`; a validação de
  identificadores/limites da fundação continua valendo.
- Alternativa rejeitada: consultas SQL na apresentação/MCP ou parsing de JSON
  em cada leitura; repositório sem ordenação explícita (mudaria `taxa_curta`/
  `taxa_longa` do MCP e gráficos).

### D6. Integração repository-first em cliente, evolução, CLI, GUI e MCP
- Criar uma fábrica de serviços de taxas no padrão das demais
  (`build_rates_services` ou equivalente) montando banco lazy,
  `SqliteRateRepository`, `RateHistoryImporter`/`RateHistoryBridge`, `DiskCache`
  e `CachedB3Client` com repositório injetado; aceita `repository=`,
  `database=`, `cache_dir=` e adaptadores falsos para testes. Os composition
  roots (`presentation/cli.py`, `presentation/gui/launch.py`) passam a usá-la.
  `CachedB3Client(cache_dir=...)` sem repositório continua funcional apenas com
  cache bruto, preservando a isolação dos testes existentes.
- `CachedB3Client`:
  - leitura sem `force`: `bridge.ensure_ready` → consulta repositório →
    aplica TTL → hit local; se miss, tenta cache bruto válido (com importação
    lazy) antes de decidir buscar da B3;
  - após aquisição B3 válida: grava o bruto (`DiskCache.put`) e persiste a
    curva no repositório em transação curta por data, carregando origem
    efetiva e TTL; falha de persistência é `PersistenceError`, registrada em log,
    sem rebaixar o resultado nem apagar o bruto;
  - `fetch_historical_rates`: resolve cada data repository-first; só datas
    ausentes vão à B3; mantém isolamento por data, progresso e o resumo de
    origem existente (`Cache (...)`, `Cache (x/y datas) + B3`, `Histórico B3`);
  - `cached_rate_dates`/`read_cached_rates` usam o repositório com fallback
    para o bruto, sem rede e sem mutar `rates/` (a reconstrução só escreve no
    banco).
- `evolution_display.py` e `application/evolution_*.py` permanecem puros; o
  cliente repository-first alimenta os mesmos callbacks. Janela `Tudo` pode
  refletir datas mais antigas do SQLite mesmo após o housekeeping do bruto.
- MCP: manter `ToolContext`/handlers e payloads (`data`, `total_registros`,
  `cached_at`, `fonte`, `taxas`, `datas_indisponiveis`), trocando o `cache`
  injetado em `_run_mcp` por um adaptador repository-first que implementa o
  protocolo `CacheReader` (ou injetando o serviço de taxas no `ToolContext`),
  com fallback para o cache bruto e backfill lazy. Nenhum handler deixa de
  retornar os campos atuais nem expõe SQL.
- Alternativas rejeitadas: fazer a GUI/CLI/MCP abrir SQL direto (viola camadas e
  guardas); manter MCP lendo só `DiskCache` (divergiria do histórico SQLite e
  não veria datas fora da retenção bruta).

### D7. Erros, concorrência e locks
- `PersistenceError` (e subclasses) permanece distinto de `CommunicationError`
  e erros de fonte. Falha de escrita após aquisição bem-sucedida: bruto válido é
  preservado, resultado adquirido continua utilizável (leitura cai para o
  bruto/fallback), erro é registrado em log. Falha de leitura do repositório
  também cai para o cache bruto quando disponível.
- Ordem de locks: `ActionLock` existente (CLI `atualizar`, preparação do MCP)
  continua externo à aquisição; o backfill lazy usa um lock dedicado de taxas
  (arquivo próprio fora de `action.lock`) para evitar auto-bloqueio quando o
  cliente já está sob `ActionLock`. Nunca adquirir `ActionLock` dentro do lock
  de taxas nem manter transação SQLite durante download/parse/escrita do bruto.
- Escritas são transações curtas (`BEGIN IMMEDIATE`) e serializadas; leitores
  usam WAL e enxergam estado consistente; `busy_timeout`/erros operacionais
  viram `PersistenceError`/`PersistenceBusyError`.
- Alternativa rejeitada: reutilizar `action.lock` no backfill (risco de
  deadlock no fluxo CLI/MCP que já segura o lock); manter transação aberta
  durante a aquisição B3 (viola a fundação).

### D8. Documentação e validação
- Atualizar `docs/misc/persistence.md` (migration 3, schema, escala 2 + literal,
  TTL/recência, retenção histórica, backfill/assinatura, consultas, repository-
  first, falha de persistência) e `docs/misc/datasources.md` (o que permanece em
  `rates/*.json`, TTL/labels, entradas legadas tratadas como miss, leitura
  vinda do SQLite). Atualizar `docs/misc/cli.md`/`mcp.md` onde houver afirmação
  de leitura apenas do cache bruto, e a seção de persistência do `README` se
  estiver desatualizada.
- Testes headless: codec/validação do híbrido literal e rejeição acima da
  escala; migration 3 idempotente; repositório (ordem, unicidade, queries,
  intervalo, `day_252`/`day_360`, rollback, concorrência); importer/bridge
  (válidos, legados ignorados, cache inalterado, lazy, preservação de datas
  antigas); TTL hoje/passado e refresh forçado; cliente repository-first sem
  rede, fallback, rótulos e falha de persistência; equivalência de evolução/
  amostragem e janela `Tudo`; MCP/CLI/GUI headless preservando payloads/estados;
  guardas de arquitetura.
- Validação final: `make lint`, `make complexity` e suíte completa (contratos
  compartilhados de migração, portas, fábricas, cliente, MCP e apresentação),
  conforme protocolo de arquitetura.

## Risks / Trade-offs

- [Literal original diverge do codec canônico] → armazenar `rate_original`
  separado e validar concordância com `rate_scaled` via normalização; testes de
  round-trip para `13,65`, `14,90` e `10.0` sem alterar `from_hybrid`.
- [64 arquivos legados não entram no SQLite] → comportamento coerente com
  `disk-cache` (eram misses); arquivos permanecem para auditoria e serão
  re-buscados quando solicitados; documentado.
- [Dados repetidos por linha (`source`/`fetched_at`/`ttl_minutes`)] → tabela
  pequena (centenas de linhas por data); schema simples e aderente ao proposal;
  normalização possível na consolidação se medição justificar.
- [TTL esquecido na leitura SQLite] → metadados na curva e testes de expiração
  da data corrente; `fetched_at` ausente trata hoje como expirado.
- [Backfill por assinatura não detecta edição com mesmo tamanho/mtime] → fluxo
  normal de escrita atualiza o repositório diretamente; assinatura é só
  reconstrução de leitura, igual ao padrão de mercado.
- [Lock dedicado x `ActionLock`] → ordem explícita e teste de ausência de
  deadlock; lock de taxas nunca é aninhado dentro de si mesmo.
- [Falha de persistência apenas logada] → resultado/bruto preservam
  funcionalidade; erro distinto em log; uma exposição de aviso na UI pode ser
  adicionada depois sem mudar o contrato de dados.
- [Sem índices para consultas por prazo] → tabela pequena nesta fase; medir na
  `sqlite-consolidation` antes de criar índices.
- [Adaptador MCP repository-first alterar payloads] → adaptador estrutural
  `CacheReader` e testes de contrato comparando campos e rótulos atuais.

## Migration Plan

1. Adicionar migration 3 (`b3_selic_rates`) e escalas/validação do híbrido
   literal; testes de codec/migração.
2. Criar porta, DTOs e `SqliteRateRepository` com substituição atômica, TTL
   metadata e consultas; testes de integração/rollback/concorrência.
3. Implementar `RateHistoryImporter`/`RateHistoryBridge` (apenas v2 válidos,
   lazy, assinatura, lock dedicado, sem alterar o bruto) e testes de backfill.
4. Integrar `CachedB3Client` repository-first (leitura, histórico, TTL, force,
   `PersistenceError`, rótulos) e a fábrica/composition roots (CLI, GUI, MCP).
5. Ligar evolução/sampling e adaptador MCP ao repositório, preservando payloads,
   estados vazios e janela `Tudo`; testes de equivalência.
6. Atualizar documentação, guardas de arquitetura e executar validação final.

Rollback: a migration 3 é aditiva e não destrutiva. Reverter o código de
integração restaura o caminho baseado em `rates/*.json` (arquivos preservados);
as tabelas novas ficam inertes. Nenhum dado do cache bruto é migrado ou
removido, e o histórico SQLite pode ser reconstruído a partir do bruto válido.
