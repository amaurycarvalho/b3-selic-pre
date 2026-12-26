# Persistência local (SQLite)

Visão geral da persistência local do `b3-selic-pre`. A fundação SQLite
(conexão, transações, migrações, backup, codec decimal, segurança, limites,
diagnóstico e fábrica) suporta o domínio Tesouro Direto normalizado, o catálogo
uniforme de séries de mercado (`market_series`), as observações exatas
(`market_observations`), as expectativas Focus (`focus_expectations`) e o estado
de importação incremental (`market_import_state`), além do histórico de taxas
SELIC Pré (`b3_selic_rates`), importados do cache bruto e consultados por
repositório. Os CSVs/JSON de aquisição continuam no cache em arquivo, inclusive
`rates/*.json` como auditoria e fallback por TTL; os snapshots JSON analíticos
legados do Tesouro foram removidos do caminho padrão e da suíte, assim como os
artefatos derivados/pré-calculados de reservas e M2; o payload pré-calculado de
mercado permanece com justificativa de desempenho medida abaixo, agora persistido
na tabela SQLite `derived_payload_cache` e chaveado pelo estado normalizado do
repositório.

## Estrutura de diretórios

O caminho deriva exclusivamente de `data_base()` em
`src/b3_selic_pre/infrastructure/xdg.py`, com a mesma política por plataforma do
cache:

| Plataforma | `data_base()` padrão | Banco |
| --- | --- | --- |
| Linux | `$XDG_DATA_HOME` ou `~/.local/share` | `<data_base>/b3-selic-pre/database/b3-selic-pre.db` |
| Windows | `%LOCALAPPDATA%` ou `~/AppData/Local` | `<data_base>\b3-selic-pre\database\b3-selic-pre.db` |
| macOS | `~/Library/Application Support` | `<data_base>/b3-selic-pre/database/b3-selic-pre.db` |

Diretórios relacionados:

```text
<data_base>/b3-selic-pre/
  database/
    b3-selic-pre.db          # banco SQLite principal
    backups/                 # backups via Connection.backup()
<XDG_CACHE_HOME>/b3-selic-pre/
  rates/                     # cache bruto/das taxas da B3
  tesouro/                   # CSV e metadados brutos do Tesouro
  market/raw/                # brutos de mercado/reservas/M2/Focus por fonte/data
  market/derived/            # artefato derivado legado (housekeeping allowlisted)
  market/precomputed/        # artefato legado (housekeeping allowlisted)
  market/reservas/           # diretórios legados (housekeeping allowlisted)
  market/m2/                 # diretórios legados (housekeeping allowlisted)
  tesouro/analytics/         # snapshots analíticos legados (housekeeping allowlisted)
  calendar/holidays/         # JSON legado de feriados (TTL pós-migração)
```

## O que fica no SQLite e o que permanece em arquivos

- **SQLite**: dados normalizados do Tesouro Direto (`source_metadata`,
  `treasury_products`, `treasury_sales`, `treasury_redemptions`,
  `treasury_coupons`, `treasury_maturities`, `treasury_inventory`) e séries
  analíticas derivadas por consulta; séries de mercado (`market_series`,
  `market_observations`), expectativas Focus (`focus_expectations`) e estado
  incremental (`market_import_state`); histórico de taxas SELIC Pré
  (`b3_selic_rates`); calendário de feriados (`holiday_years`, `holidays`,
  `idx_holidays_year`), estado do cache bruto verificado (`raw_cache_state`),
  auditoria de migração (`cache_migration_audit`) e cache derivado de mercado
  (`derived_payload_cache`).
  O schema é versionado por `PRAGMA user_version`; as migrações 1–5 são
  não destrutivas e o banco é criado de forma lazy na primeira operação que
  precisar de persistência.
- **Arquivos**: os CSV/JSON de aquisição do Tesouro (CKAN e BTD normalizado)
  permanecem fora do banco em `$XDG_CACHE_HOME/b3-selic-pre/tesouro/`, assim
  como settings em `~/.config/b3-selic-pre/settings.json` e logs. Nenhum
  arquivo bruto é armazenado dentro do SQLite; uma falha de persistência não
  apaga um cache bruto válido.
- **Conexão**: `Database(path=...)` aceita override explícito apenas para testes;
  em produção o caminho deriva somente de `data_base()`. Arquivos SQLite de
  terceiros não são anexados à conexão principal (`SQLITE_LIMIT_ATTACHED=0`).

## Conexão, transação e concorrência

`src/b3_selic_pre/infrastructure/persistence/database.py` é o único módulo que
chama `sqlite3.connect`. Cada unidade de trabalho abre uma conexão própria,
configurada antes de qualquer SQL:

- `PRAGMA foreign_keys = ON`
- `PRAGMA trusted_schema = OFF`
- `PRAGMA journal_mode = WAL` (aplicado na inicialização e verificado na
  abertura; a troca para WAL tolera concorrência na primeira inicialização)
- `PRAGMA busy_timeout = 5000` (configurável internamente; padrão 5000 ms)

As opções defensivas e os limites também são aplicados em toda conexão,
incluindo conexões auxiliares de backup, integridade, migração e teste.

Transações são explícitas e curtas (`transaction.py`): `BEGIN IMMEDIATE`,
commit no sucesso e rollback em qualquer falha. A conexão é fechada ao final da
unidade de trabalho e nunca permanece em transação durante download ou
processamento externo. O `ActionLock` existente continua guardando a orquestração
de aquisição, na ordem `ActionLock` → transação curta → liberar transação →
liberar lock. Leitores concorrentes usam WAL; escritores são serializados e erros
`SQLITE_BUSY`/operacionais são mapeados para `PersistenceError` e
`PersistenceBusyError`, distintos de `CommunicationError`.

## Migrações versionadas

`src/b3_selic_pre/infrastructure/persistence/migrations.py` usa
`PRAGMA user_version` como versão do schema, com registro ordenado append-only
(`Migration(version, statements, description, destructive)`). Somente migrações
pendentes são aplicadas, em ordem, dentro de uma transação:

- Falha em qualquer instrução reverte a transação e preserva a versão anterior
  (`PersistenceMigrationError`).
- Migrações marcadas com `destructive=True` não rodam automaticamente.
- A inicialização é idempotente e suporta GUI e CLI concorrentes sem estado
  parcialmente migrado.
- A migration 3 (`b3_selic_rates`) é aditiva e não destrutiva; reaplicar as
  migrações mantém `user_version = 5` e preserva os dados existentes.
- A migration 4 cria `holiday_years`, `holidays`, o índice `idx_holidays_year`
  e a tabela de apoio `raw_cache_state`, também de forma aditiva.
- A migration 5 cria `cache_migration_audit` (domínio, chave, status
  `imported`/`already_present`/`conflict`/`preserved_invalid`/`failed`, motivo,
  hash, linhas e instante) e `derived_payload_cache` (tipo/chave, versão de
  schema, fontes, `latest_data_date`, `generated_at`, `payload_json` e checksum
  SHA-256), e reconstrói `b3_selic_rates` em transação única para aceitar a
  origem `LegacyCache` preservando todas as linhas; falha reverte a versão e as
  linhas anteriores.

## Auditoria, hardening e backfill da migração

O relatório headless e somente leitura é exposto pela função
`build_migration_report` e pela CLI:

```bash
b3-selic-pre auditoria-migracao
b3-selic-pre auditoria-migracao --backfill-verificacao
b3-selic-pre auditoria-migracao --cache-dir /caminho/alternativo
```

O relatório abre o banco em modo `mode=ro&immutable=1` (sem criar ou alterar o
banco, arquivos WAL/SHM, tabelas ou cache) e lista por domínio (`rates`,
`market`, `calendar`, `tesouro` e `derived_artifacts`) as contagens de arquivos
importados, já presentes, pendentes, legados, inválidos, conflitos, falhos e
verificados, com o motivo de cada preservação, conflito ou falha. Cada entrada
distingue dados normalizados, brutos pendentes e artefatos legados ignorados;
uma falha de importação aparece com o motivo e o arquivo preservado em vez de
sumir com a ausência silenciosa de dados.

A importação legada é pré-validada fora da transação, importa somente chaves
ausentes e nunca sobrescreve uma data já persistida: conteúdo igual é
`already_present`, conteúdo diferente é `conflict` e o SQLite e o arquivo bruto
permanecem intactos. A escrita é transacional, a verificação em
`raw_cache_state` só é registrada depois de reler os registros persistidos e
confirmar que correspondem à entrada validada, e a falha de persistência
reverte a transação, preserva o bruto, não registra verificação e aparece como
`failed` na auditoria.

Para dados já persistidos sem carimbo, `--backfill-verificacao` (ou
`backfill_verifications`) grava o carimbo apenas quando o arquivo bruto ainda
existe e corresponde aos dados normalizados: nas taxas a curva persistida deve
coincidir com a entrada; em mercado/calendário a fonte/ano precisa estar
presente; no Tesouro `import_sha256` de `source_metadata` deve coincidir com o
hash do CSV/BTD e a origem precisa ter linhas. Hash divergente, dado ausente ou
carimbo já existente não são alterados nem renovados, então o backfill é
idempotente e preserva o primeiro `verified_at` (incluindo os arquivos do
Tesouro que antes ficavam sem carimbo).

## Backup, restauração e recuperação

A integridade é verificada com `PRAGMA integrity_check`
(`infrastructure/persistence/integrity.py`). Banco corrompido ou incompatível
gera erro explícito (`PersistenceCorruptionError`) com o caminho do arquivo e
nunca é descartado silenciosamente.

O backup usa `Connection.backup()` em `infrastructure/persistence/backup.py`
(nunca cópia simples do arquivo ativo em WAL) e é salvo por padrão em
`<data_base>/b3-selic-pre/database/backups/`. A restauração valida o backup com
`integrity_check`, preserva a versão atual em `<banco>.pre-restore` e restaura
pela mesma API de backup.

Procedimento pela API Python:

```bash
# Gerar um backup consistente (pode ser executado com o banco em uso em WAL)
python -c "from b3_selic_pre.infrastructure.persistence.database import Database; \
from b3_selic_pre.infrastructure.persistence.backup import backup_database; \
print(backup_database(Database()))"

# Validar e restaurar um backup (idealmente com a aplicação fechada)
python -c "from b3_selic_pre.infrastructure.persistence.database import Database; \
from b3_selic_pre.infrastructure.persistence.backup import restore_backup; \
print(restore_backup('/caminho/do/backup.db', Database()))"
```

Recuperação:

1. **A partir de backup**: valide o arquivo escolhido e execute
   `restore_backup(backup_path, Database())`; o arquivo atual fica preservado
   como `b3-selic-pre.db.pre-restore`.
2. **A partir de arquivos brutos**: feche a aplicação, mova o banco corrompido
   (sem apagá-lo) para outro nome e deixe a inicialização lazy criar um banco
   novo. Os caches brutos em `$XDG_CACHE_HOME/b3-selic-pre/` continuam
   disponíveis para repopular os dados nas fases de migração.
3. Nunca descarte o banco corrompido antes de copiar o arquivo e registrar o
   erro; a aplicação não faz descarte automático.

## Retenção por domínio e housekeeping dos dados brutos

O SQLite é a fonte durável; os arquivos brutos de aquisição são auditoria e
fallback temporário. O histórico normalizado permanece sem exclusão automática,
exceto pela janela explícita de três anos do calendário. Um arquivo bruto só é
removido quando: (1) a persistência foi verificada (hash/linhas presentes no
SQLite), (2) o TTL de graça contado da verificação venceu, (3) o lock do domínio
foi obtido, e (4) o arquivo não mudou desde a verificação nem está corrompido ou
fora do padrão. Leituras somente cache nunca removem, renomeiam nem alteram
arquivos.

| Domínio | Arquivo bruto | TTL de graça |
| --- | --- | --- |
| SELIC Pré | `rates/*.json` | 30 dias pós-verificação (configurável por `max_age_days`) |
| Mercado | `market/raw/<fonte>/<data>.json` | 30 dias pós-verificação |
| Reservas | `market/raw/bcb_sgs_13621/snapshot.json` | 30 dias pós-verificação |
| M2 / snapshots mensais | `market/raw/bcb_sgs_27810|27842/snapshot.json` | 90 dias pós-verificação |
| Focus | `market/raw/bcb_focus/focus.json` | 30 dias pós-verificação |
| Tesouro / BTD | CSVs, metadados e `estoque-btd.json` | 30 dias pós-importação verificada |
| Calendário | `calendar/holidays/*.json` | 30 dias pós-migração verificada |

O carimbo de verificação fica em `raw_cache_state(domain, key, verified_at,
verified_hash)`, preservando o primeiro instante de verificação enquanto o hash
do arquivo não mudar. Cada domínio executa a limpeza sob seu lock (taxas,
mercado e Tesouro têm locks dedicados; o calendário usa o lock do calendário) e
ignora silenciosamente arquivos modificados, corrompidos, não verificados ou
fora do padrão. Falha de persistência ou hash divergente preserva o bruto e os
dados anteriores.

As pontes repository-first (`RateHistoryBridge`, `MarketRepositoryBridge` e
`TesouroRepositoryBridge`) tratam a ausência do bruto expirado como estado
normal: o SQLite continua respondendo sem rede e sem esvaziar o repositório,
nenhum arquivo é recriado e a leitura somente cache não acessa a rede. Após o
TTL, a recuperação de um banco perdido depende do backup SQLite; a reconstrução
pelos arquivos brutos não está mais disponível. O backup não bloqueia a
limpeza; a documentação e os testes de backup/restauração registram essa
dependência.

## Representação decimal e escalas

`src/b3_selic_pre/infrastructure/persistence/decimal_codec.py` centraliza a
conversão decimal, sem `float` e sem arredondamento silencioso:

- `to_scaled` / `from_scaled`: `Decimal` ↔ `INTEGER` escalado por `10**scale`
  (padrão), com validação de finitude, escala, limite int64 e preservação de
  nulo.
- `to_text` / `from_text`: `Decimal` ↔ `TEXT` canônico em ponto fixo, para
  precisão variável.
- `to_hybrid` / `from_hybrid`: par `scaled` + `original` consistente, reservado
  a `b3_selic_rates.rate`, mantendo a semântica canônica do codec.
- `rate_codec.encode_rate_literal` / `decode_rate_literal`: validação híbrida
  do literal recebido (escala 2, sem arredondamento, rejeitando não finito,
  excesso de casas, formato inválido e overflow) e preservação do literal
  original (`13,65`, `14,90`, `10.0`) para leitura sem alterar `to_hybrid` /
  `from_hybrid`.
- `REAL` fica restrito a derivados explicitamente aproximados
  (percentuais/gráficos e projeções estatísticas), nunca a valores financeiros.

Política de arredondamento: `ROUNDING_POLICY = "reject"`. Valores com mais casas
que a escala são rejeitados com `DecimalCodecError`; arredondamento só ocorre
por chamada explícita a `quantize_explicit(value, scale, rounding=...)`.
Em SQL, filtre/ordene/agrupe sobre o `INTEGER` escalado e evite `AVG()` (que
retorna `REAL`): use `SUM` inteiro e divisão `Decimal` no Python.

Registro de escalas por campo (`FIELD_SCALE_REGISTRY`) e por série de mercado
(`MARKET_SERIES_SCALES`, alinhado ao catálogo `MERCADO` em
`application/market/catalog.py`):

| Campo/série | Escala (casas decimais) |
| --- | --- |
| `tesouro.venda.pu` | 6 |
| `tesouro.venda.quantidade` | 2 |
| `tesouro.venda.valor` | 2 |
| `tesouro.resgate.pu` | 6 |
| `tesouro.resgate.quantidade` | 2 |
| `tesouro.resgate.valor` | 2 |
| `tesouro.estoque.pu` | 6 |
| `tesouro.estoque.quantidade` | 2 |
| `tesouro.estoque.valor_estoque` | 2 |
| `tesouro.estoque_btd.valor_estoque` | 2 |
| `b3_selic_rates.rate` | 2 (híbrido escalado + original) |
| `market_series` / `usd_brl` | 4 |
| `market_series` / `dol_front` | 7 |
| `market_series` / `xau_usd` | 12 |
| `market_series` / `gold_brl_g` | 4 (somente metadado de catálogo) |
| `market_series` / `reserves_usd` | 2 |
| `market_series` / `m2` | 2 |

Escala ausente, desconhecida ou inválida é rejeitada por `scale_for(...)` e
`validate_scale(...)`. O profiling dos caches reais do Tesouro confirmou PU com
até 6 casas e quantidade/valor/valor de estoque com 2 casas. O valor de estoque
do BTD é normalizado explicitamente para centavos com `quantize_explicit` e
`ROUND_HALF_UP` antes da persistência, removendo o ruído de ponto flutuante do
XLSX sem arredondamento implícito no codec.

### Profiling das séries de mercado (read-only, 2026-12-22)

| Fonte/série | Origem analisada | Pontos/intervalo | Casas observadas | Escala e justificativa |
| --- | --- | --- | --- | --- |
| `usd_brl` | `bcb_sgs_1` no cache local | 310 (2025-09-25..2026-12-21) | até 4 (4,8973..5,9708) | 4 casas |
| `dol_front` | sem cache local; fixtures B3/DOL (`5420` -> `5,42`) | contrato B3 dividido por 1000 | 2 nas fixtures; até 7 pela fórmula | 7 casas previstas para preço da B3 com 4 casas / 1000 |
| `xau_usd` | `yahoo_gc_f` no cache local | 541 (2024-10-30..2026-12-22) | até 12 (ruído float32, ex.: 2800.800048828125) | 12 casas preserva o literal JSON |
| `gold_brl_g` | `ouro_derivado` legado no cache local | 314 (2025-09-25..2026-12-22) | até 13 | apenas metadado de catálogo; derivado na leitura e não persistido |
| `reserves_usd` | `bcb_sgs_13621` snapshot local | 754 (2023-12-18..2026-12-17) | 1 | 2 casas |
| `m2` | snapshots `bcb_sgs_27810`/`27842` locais | 143/142 (2014-12..2026-10/09) | 1 | 2 casas; ambas as fontes preservadas |

Valores acima da escala são rejeitados pelo codec; a importação lê o JSON com
`parse_float=Decimal` para não passar por `float`. Valores vindos de adaptadores
em memória (`MarketQuote.valor: float`) cruzam a persistência por
`Decimal(str(valor))` com validação de escala, mantendo os cálculos existentes
em `float`.

## Schema normalizado do Tesouro Direto

A migration 1 em `DEFAULT_MIGRATIONS` cria o schema normalizado:

- `source_metadata`: proveniência por origem lógica (`vendas`, `recompra`,
  `cupom`, `vencimento`, `estoque`, `estoque-btd`), com hashes de conteúdo
  (`content_sha256`) e do arquivo importado (`import_sha256`), timestamps,
  contagem, datas, `resource_id`/URL, `reference_month`, publicação e URLs do
  BTD, além de `schema_version`.
- `treasury_products`: identidade por `(tipo_titulo, vencimento)`; vencimento
  vazio representa o agregado do BTD.
- `treasury_sales`, `treasury_redemptions`, `treasury_coupons` e
  `treasury_maturities`: valores escalados exatos (`pu_e6`, `quantidade_e2`,
  `valor_e2`), chaves únicas e `occurrence` para preservar linhas idênticas
  sem duplicar reimportações.
- `treasury_inventory`: estoque mensal com discriminador `source`
  (`ckan`/`btd`), `pu_e6`/`quantidade_e2` nulos apenas no BTD agregado e
  `valor_estoque_e2`; índices mínimos de data/mês e `(source, mes)`.

`occurrence` é calculada deterministicamente na ordem da origem para linhas
idênticas; chaves repetidas com valores diferentes já são distinguidas pelos
demais campos da chave. A substituição é sempre por origem inteira dentro de
uma transação curta, portanto reimportações não acumulam ocorrências. Upsert de
produtos preserva linhas compartilhadas entre fontes. `SqliteTesouroRepository`
(`infrastructure/persistence/repositories/tesouro_repository.py`) implementa a
porta `TesouroRepository` com SQL estático e parâmetros, sem SQL dinâmico;
agregações financeiras usam inteiros escalados e conversão `Decimal` na
aplicação, sem `AVG` e sem `float`. `application`/`domain` não conhecem SQL
nem `sqlite3`.

A importação (`TesouroImporter`) valida integralmente a origem antes da
transação, calcula o hash dos bytes brutos e não reimporta quando o hash e as
linhas já persistidas coincidem. Quando o banco está vazio ou o hash diverge, o
cache bruto reconstrói a origem sem rede; a falha reverte a transação, preserva
os dados anteriores e mantém o arquivo bruto. Produtos não são apagados ao
substituir uma origem. A sobreposição BTD do estoque consulta o repositório e
acrescenta somente meses estritamente posteriores ao maior mês do CKAN, sem
duplicar meses coincidentes.

As séries `estoque`, `demanda` e `fluxo` são produzidas por
`RepositoryTesouroSeriesProvider` a partir de consultas ao repositório,
reutilizando taxonomia, percentuais, fluxo líquido, buckets e janelas. A
retenção de três anos é relativa ao `latest_data_date` (incluindo o mês do BTD
quando mais recente), sem datas futuras; as linhas normalizadas completas
permanecem no banco. A invalidação é por hash da origem: vendas afetam
demanda/fluxo, recompra afeta fluxo e estoque/BTD afetam estoque. O caminho
padrão da GUI/CLI não grava novos snapshots JSON analíticos; os snapshots
legados permanecem apenas como referência de contrato e testes de equivalência.

## Schema de feriados (migration 4)

A migration 4 cria o repositório SQLite do calendário:

- `holiday_years(year INTEGER PRIMARY KEY, source, source_url, fetched_at,
  ttl_seconds, published CHECK (published IN (0,1)))`: metadados anuais, TTL
  por recência, cache negativo de ano futuro não publicado e estado de
  publicação.
- `holidays(date PRIMARY KEY, year REFERENCES holiday_years(year) ON DELETE
  CASCADE, name, category CHECK (category IN ('ANBIMA','B3')))`: feriados por
  data com a origem de cada item; o índice `idx_holidays_year` atende a
  listagem/leitura do ano.
- `raw_cache_state(domain, key, verified_at, verified_hash, PRIMARY KEY
  (domain, key))`: carimbo de verificação usado pelo housekeeping dos arquivos
  brutos.

`SqliteHolidayRepository` (`infrastructure/persistence/repositories/
calendar_repository.py`) implementa `HolidayRepository`: anos passados
publicados são imutáveis, ano corrente/futuro usa TTL curto, ano futuro não
publicado usa cache negativo, leituras somente cache não alteram banco nem
arquivos, escritas são atômicas sob o lock dedicado do calendário e o
housekeeping remove anos fora de `[ano_corrente - 3, ano_corrente + 1]`
preservando o ano corrente. O parser ANBIMA extrai feriados como `ANBIMA` e
injeta os recessos de 24/12 e 31/12 como `B3`; CLI, MCP, view-model e
exportações propagam a categoria por item.

A importação lazy do JSON legado (`calendar/holidays/{ano}.json`) é read-only
para os arquivos, valida `schema_version`, infere os recessos B3 conhecidos e
não sobrescreve anos já persistidos nem grava anos parciais de arquivos
inválidos. Sem cache persistido e com falha da ANBIMA, o calendário cai para a
regra de fim de semana e expõe `calendario_indisponivel`; com cache anterior,
reutiliza-o como `defasado`. O JSON legado só pode ser removido após a migração
verificada e o TTL de graça de 30 dias (ver housekeeping de brutos).

## Schema do histórico de taxas SELIC Pré (migration 3)

A migration 3 cria `b3_selic_rates`:

- `reference_date TEXT NOT NULL` (AAAA-MM-DD), `day_252 INTEGER NOT NULL
  CHECK (day_252 >= 0)` e `day_360 INTEGER NOT NULL CHECK (day_360 >= 0)`.
- `rate_scaled INTEGER NOT NULL` na escala 2 e `rate_original TEXT NOT NULL`
  com o literal exato recebido; a leitura reconstrói `RateRecord` com o literal
  original e ordena por `day_252`.
- `source TEXT NOT NULL CHECK (source IN ('GetList', 'GetDownloadFile'))`,
  `fetched_at TEXT NOT NULL` e `ttl_minutes INTEGER` positivo ou nulo.
- Chave primária `(reference_date, day_252, day_360)` garantindo unicidade por
  data e prazo; não há índices extras nesta fase.

`ttl_minutes` é o TTL aplicável à data corrente (datas passadas usam `NULL` e
nunca expiram). A expiração só é aplicada à data de hoje usando `fetched_at`
como referência e tanto o TTL armazenado quanto o TTL solicitado pelo cliente;
`fetched_at` ausente ou inválido na data corrente é tratado como expirado. A
validação da curva é integral antes da transação: lista não vazia, datas ISO,
prazos únicos e não negativos, origem permitida, `ttl_minutes` válido e taxas na
escala 2 com literal preservado. A gravação substitui toda a curva da data em
uma única transação `BEGIN IMMEDIATE`; falha reverte e preserva a curva
anterior.

`SqliteRateRepository` (`infrastructure/persistence/repositories/
rates_repository.py`) implementa a porta `RateHistoryRepository` de
`application/selic_pre/ports.py` com SQL estático e parametrizado: leitura por
data e lista de datas (`read_curve`, `read_curves`), intervalo inclusivo e
listagem de metadados (`read_dates`, `read_entries`), consulta por prazo
(`read_by_day_252`, `read_by_day_360`), `latest_date` e `replace_curve`
atômico. As consultas retornam curvas ordenadas por `day_252`, metadados com
contagem/`fetched_at`/origem e pontos de prazo com data e origem. `application` e
`domain` não conhecem SQL nem `sqlite3`.

A leitura repository-first do cliente de taxas, da evolução e do MCP aplica TTL
somente à data corrente, cai para o cache bruto válido quando o repositório não
tem a data e usa `PersistenceError` (distinto de `CommunicationError`/erro de
fonte) para falhas de persistência. Falha de escrita após aquisição válida
preserva o cache bruto e o resultado adquirido, reverte a transação e é
registrada em log sem rebaixar a resposta.

## Importação do histórico válido e ponte lazy

`RateHistoryImporter` em `infrastructure/persistence/rates_importer.py` lê
`rates/*.json` sem modificar os arquivos e importa somente entradas válidas:
`schema_version` 2, `complete = true`, `expected_count` igual à quantidade de
registros, `source` permitido, `cached_at` ISO válido, `ttl_minutes` válido e
taxas na escala 2. Entradas no formato legado v1 (`cached_at`, `ttl_minutes`,
`records`, opcional `version`, sem metadados de completude) são tratadas por um
adaptador separado (`rates_legacy_adapter.py`), que valida os mesmos invariantes
estruturais da curva, normaliza literais com espaços/CR, grava a origem
explícita `LegacyCache` e importa somente datas ausentes; não infere
`GetList`/`GetDownloadFile`. Entradas legadas inválidas ou incompletas
continuam miss, não são importadas e permanecem intactas. A importação preserva
a origem, o `cached_at` como `fetched_at` e o TTL do cache.

A política de taxas legadas é não destrutiva: o arquivo legado permanece no
disco em sucesso, conflito ou falha e não entra na remoção automática do
housekeeping, porque arquivos v1 não trazem `expected_count`/`complete` para
comprovar a completude original. Datas legadas já presentes com conteúdo
diferente são conflitos reportados e nunca sobrescritas; a auditoria em
`cache_migration_audit` registra `imported`, `already_present`, `conflict`,
`preserved_invalid` ou `failed` com o motivo. O `DiskCache` só apaga entradas
inválidas do schema corrente (v2); leituras e buscas normais nunca removem
entradas legadas, que ficam disponíveis para o caminho de migração.

`RateHistoryBridge` (`infrastructure/persistence/rates_bridge.py`) reconstrói o
repositório de forma lazy pela assinatura dos arquivos brutos (caminho, tamanho
e `mtime_ns`), sem reimportar a cada leitura. O backfill usa um lock dedicado de
taxas fora de `action.lock`, nunca apaga datas do SQLite ausentes do cache bruto
e não altera o cache bruto. Reimportações idênticas não reescrevem a curva nem
renovam `verified_at`, e a gravação de uma curva invalida a assinatura da ponte
em vez de marcar todo o `rates/` como sincronizado; a próxima sincronização,
leitura repository-first ou housekeeping importa as entradas v2 pendentes.

O housekeeping de `rates/*.json` importa as entradas v2 válidas e as entradas
legadas v1 elegíveis ainda ausentes sob o mesmo lock de taxas antes da limpeza e
só então remove os brutos verificados cujo TTL de graça configurável venceu (30
dias por padrão). Falha na importação automática é registrada em log e impede
qualquer remoção, preservando todos os brutos; entradas legadas inválidas
continuam miss e inalteradas, arquivos legados válidos permanecem no cache
mesmo após a importação e arquivos v2 recém-importados permanecem durante o TTL
de graça. O caminho de limpeza para repositórios sem `replace_curve` permanece
inalterado.

## Catálogo de séries e fontes de mercado

O catálogo puro em `src/b3_selic_pre/application/market/catalog.py` é a única
fonte de verdade para identificadores lógicos, nomes, unidades, periodicidade,
fontes primária/alternativa, regras de interpretação, método e escala; não tem
I/O, SQL nem `sqlite3`. O repositório faz upsert idempotente das linhas em
`market_series` ao garantir o schema e valida série/fonte/escala antes de gravar.
Adicionar uma série futura exige atualizar o catálogo, sem nova migração
(migração contém apenas DDL).

| Série lógica | Unidade | Periodicidade | Fonte primária | Fonte alternativa | Método | Escala |
| --- | --- | --- | --- | --- | --- | --- |
| `usd_brl` | `BRL/USD` | diária | `bcb_sgs_1` | `b3_bdi` | oficial | 4 |
| `dol_front` | `BRL/USD` | diária | `dol_front` | — | oficial | 7 |
| `xau_usd` | `USD/oz` | diária | `yahoo_gc_f` | — | oficial | 12 |
| `gold_brl_g` | `BRL/g` | diária | `yahoo_gc_f` (entrada) | `bcb_sgs_1` | derivado | 4 |
| `reserves_usd` | `USD_milhoes` | diária | `bcb_sgs_13621` | — | oficial | 2 |
| `m2` | `BRL_mil` | mensal | `bcb_sgs_27810` | `bcb_sgs_27842` | oficial | 2 |

Fontes de observações: `bcb_sgs_1`, `b3_bdi`, `dol_front`, `yahoo_gc_f`,
`bcb_sgs_13621`, `bcb_sgs_27810` e `bcb_sgs_27842`; a fonte `bcb_focus` é
tratada separadamente em `focus_expectations`. `ouro_derivado` é legado e não é
persistido (o ouro em R$/g é derivado na leitura). Séries ou fontes desconhecidas
são rejeitadas com erro explícito.

## Schema de mercado e Focus (migration 2)

A migration 2 em `DEFAULT_MIGRATIONS` é aditiva e cria:

- `market_series(series_id PRIMARY KEY, name, description, unit,
  primary_source, alternative_source, periodicity, interpretation_rules,
  method, scale CHECK (scale >= 0))`.
- `market_observations(series_id REFERENCES market_series(series_id),
  reference_date, source_key, value_scaled INTEGER, unit, method, fetched_at,
  imported_at, PRIMARY KEY (series_id, reference_date, source_key))`. A chave
  preserva todas as fontes da mesma data, permite revisão por upsert do valor e
  `fetched_at`, e atende consultas por série e intervalo de datas sem índice
  especulativo. Ausência de fonte não vira zero.
- `focus_expectations(indicator, reference_year, publication_date DEFAULT '',
  statistic, source_key, value_text, fetched_at, imported_at, PRIMARY KEY
  (indicator, reference_year, statistic, source_key, publication_date))`.
  `publication_date = ''` é a sentinela de publicação desconhecida para
  documentos legados; a data de publicação não é inferida de `cached_at`. O
  valor é texto decimal canônico de precisão variável; estatísticas são
  `mediana`, `minimo` e `maximo`. A consulta escolhe a publicação mais recente
  por ano/estatística e preserva o histórico importado.
- `market_import_state(source_key PRIMARY KEY, content_hash, imported_at,
  last_reference_date)`.

`value_scaled` é convertido pelo codec central com a escala da série do
catálogo, rejeitando não finitos, excesso de escala e overflow int64 sem
arredondamento. `gold_brl_g` não recebe observações: o ouro em R$/g é derivado
na leitura de `xau_usd` e `usd_brl`, mantendo `metodo = derivado` e as fontes de
entrada; `cache_defasado` também é calculado na leitura pela idade do último
valor válido e nunca é gravado como observação.

## Importação incremental e reconstrução do cache bruto

`MarketImporter` em `infrastructure/persistence` importa, sem rede e sem
escrever no cache, os JSONs por data (`bcb_sgs_1`, `b3_bdi`, `dol_front`,
`yahoo_gc_f`), os snapshots (`bcb_sgs_13621`, `bcb_sgs_27810`,
`bcb_sgs_27842`) e o documento Focus v1/v2. A leitura usa
`json.loads(..., parse_float=Decimal)`; entrada malformada é rejeitada antes da
transação e arquivos brutos permanecem intactos. O hash consolidado por fonte é
comparado com `market_import_state.content_hash`; fonte inalterada não é
reimportada, conteúdo alterado faz upsert incremental e observações históricas
nunca são apagadas nesta fase. O histórico normalizado é preservado no SQLite; o cache bruto segue o TTL de
graça pós-verificação (30 dias; 90 dias para M2 e snapshots mensais) e pode ser
removido pelo housekeeping sob lock sem esvaziar nem recriar o repositório. Os
artefatos derivados de reservas e M2 foram removidos: o payload é construído a
partir das consultas ao repositório. O artefato pré-calculado de mercado foi
mantido apenas com justificativa de desempenho (ver benchmark abaixo).

`MarketRepositoryBridge` (`infrastructure/persistence/market_bridge.py`) é a
ponte repository-first: reconstrução lazy a partir do cache bruto quando o
repositório está vazio/desatualizado, sem rede e sem modificar o cache, com
fallback para leitura legada quando não há dados persistidos aplicáveis (por
exemplo `ouro_derivado` legado sem XAU/USD persistido). O fluxo de leitura de
câmbio/ouro, reservas e M2 consulta o repositório: câmbio usa BCB SGS 1 na
janela senão B3; DOL é lido de `dol_front`; ouro é derivado de XAU/USD e USD/BRL
persistidos; reservas usam `bcb_sgs_13621`; M2 preserva 27810 e 27842 com 27810
prevalecendo na série efetiva. Focus é lido de `focus_expectations` com a
publicação mais recente por ano/estatística.

O caminho de escrita do refresh (mercado, reservas e M2) grava primeiro o cache
bruto validado e depois importa no repositório em transações curtas sob
`ActionLock` (`BEGIN IMMEDIATE`); apenas o payload pré-calculado de mercado é
mantido como cache derivado justificado, em `derived_payload_cache` no SQLite,
enquanto reservas e M2 são calculados diretamente do repositório. O refresh de
mercado não grava mais `ouro_derivado`: o ouro em R$/g é derivado na leitura das
séries persistidas de XAU/USD e USD/BRL, mantendo apenas fallback somente
leitura para bases não migradas. A chave do derivado de mercado combina o
estado normalizado (`market_import_state.content_hash` e
`last_reference_date` das fontes aplicáveis, sem `ouro_derivado`), os parâmetros
de resolução/projeção do `MarketConfig` e a versão do esquema; payload com
schema ou checksum inválido é miss e recalculado a partir do repositório sem
rede. A retenção de três anos usa `latest_data_date`, e leituras/escritas usam
transações curtas; o contrato fica atrás de porta injetável na infraestrutura de
persistência. Reservas e M2 consultam o repositório primeiro para frescor e
início incremental quando a série já está persistida, mantendo o snapshot bruto
como aquisição/auditoria. Falha de persistência é `PersistenceError` (distinta de
`CommunicationError` e de erro de fonte), reverte a transação, preserva os dados
anteriores e o cache bruto, não rebaixa o resultado da aquisição e é reportada
pelo resultado do refresh (`erros_persistencia`/`erro_persistencia`) e em log.
Leitores usam WAL e enxergam dados consistentes; escritores são serializados.

## Revisão de artefatos derivados e benchmark (2026-12-22)

O inventário de derivados avaliou `MarketPrecomputeCache` (`derived/` e
`precomputed/`) para mercado, reservas e M2 em cópia temporária dos dados locais,
comparando o payload com artefato versus repository-only (medianas de 7
execuções, mesma máquina, relógio fixo):

| Payload | Com artefato | Repository-only | Regressão | Decisão |
| --- | --- | --- | --- | --- |
| Mercado (Dólar/Ouro) | 10,38 ms | 1.248,13 ms | +1.237,75 ms (+11.920%) | manter artefato `precomputed/` |
| Reservas Internacionais | 222,64 ms | 228,19 ms | +5,54 ms (+2,5%) | remover artefato; payload do repositório |
| M2 | 409,22 ms | 408,30 ms | -0,91 ms (-0,2%) | remover artefato; payload do repositório |

Critério do design: manter somente quando os valores/formas forem equivalentes e
a regressão de carga ultrapassar o limite tolerável (`<= 10%` ou `<= 100 ms`).
A equivalência dos payloads foi verificada removendo apenas `gerado_em`. O
artefato de mercado é mantido porque a carga repository-only excede em muito o
critério; seu `derived/` duplicado foi removido e apenas `precomputed/` permanece.
Reservas e M2 não gravam nem leem artefatos no caminho padrão; diretórios
legados remanescentes são ignorados e podem ser removidos pelo housekeeping de
pré-cálculo. Os caches/snapshots analíticos legados do Tesouro
(`TesouroAnalyticsCache`, `TesouroSeriesCache` e o adaptador legado de
`TesouroPrecompute`) foram removidos; `RepositoryTesouroSeriesProvider` e
`TesouroRepositoryPrecompute` continuam sendo o caminho único.

## Housekeeping de artefatos legados

Os artefatos derivados/pré-calculados legados são tratados somente por uma
allowlist explícita: `market/derived`, `market/reservas/precomputed`,
`market/m2/precomputed`, `tesouro/analytics`, `market/precomputed` antigo e
`market/raw/ouro_derivado`. `rates/*.json` fica fora da remoção automática. O
comando é simulado por padrão e só remove com `--executar`:

```bash
b3-selic-pre limpeza-legado
b3-selic-pre limpeza-legado --executar
```

A execução ocorre sob lock externo ao cache (`legacy-artifacts.lock`) e só
considera removível um artefato allowlisted cujo equivalente normalizado
esteja presente/verificado no SQLite. Na primeira execução real o hash do
arquivo é registrado em `raw_cache_state(domain='legacy_artifacts', ...)` e o
prazo de graça de 30 dias começa; só depois dele o arquivo inalterado é
removido e o banco normalizado permanece intacto. Execuções de simulação não
removem nem gravam carimbos. Symlinks, nomes fora da allowlist, arquivos
corrompidos, arquivos modificados após a verificação e artefatos sem equivalente
normalizado são preservados com o motivo no relatório, sem interromper a
limpeza dos demais.

## Benchmark de desempenho e índices (2026-12-22)

Matriz executada em cópia temporária dos caches locais (`~/.cache/b3-selic-pre`,
`~/.local/share`), processo Python separado, sem alterar os dados do usuário:

| Operação | Medição |
| --- | --- |
| Inicialização lazy (migrações 1–5 em banco vazio) | 64,2 ms (medido até a 4; a 5 é aditiva) |
| Importação `rates/*.json` (62 arquivos válidos) | 3,60 s |
| SELIC Pré: listar datas + ler curva + última data | 13,9 ms |
| Tesouro: importação completa (CSV + BTD) | 21,15 s |
| Tesouro: carga das séries estoque / apetite / visão geral | 1,22 / 7,06 / 4,45 ms |
| Mercado: importação completa (datas, snapshots, Focus) | 16,67 s |
| Mercado: payload com artefato pré-calculado | 7,68 ms (repository-only: 1.248 ms, ver acima) |
| Reservas: payload repository-only | 25,05 ms |
| M2: payload repository-only | 12,55 ms |
| Pico de memória (tracemalloc): payload de mercado / séries Tesouro | 100,5 / 48,8 KB |
| Calendário: importação lazy do JSON legado (1 ano) | 0,026 s |
| Banco consolidado / WAL / SHM | 21,82 MB / 0 MB / 0 MB |
| Backup via `Connection.backup()` + `integrity_check` | 21,82 MB em 2,32 s |

As sub-abas do Tesouro (estoque, demanda, fluxo e visão geral) carregam em
milissegundos; o custo dominante da primeira carga é a importação dos CSVs/BTD
para o SQLite, não a agregação em Python. Por isso não foi adotada agregação SQL
com `SUM` escalado nesta consolidação, preservando o cálculo `Decimal` e as
regras financeiras atuais com equivalência verificada pela suíte existente.

Conexões por payload (contagem instrumentada): mercado 7, reservas 1, M2 2.
Como o custo observado dos payloads repository-only é de milissegundos e o
mercado usa artefato justificado, não houve redução adicional de roundtrips
nesta fase; assinaturas de cache bruto passaram a ser reutilizadas sem percorrer
todos os arquivos em leituras repetidas e o parse de CSV/JSON é evitado quando o
hash e os registros já coincidem no SQLite.

Avaliação dos índices candidatos sobre cópia do banco de produção (sem criar
índices na aplicação):

| Candidato | Medição antes | Medição com índice | Decisão |
| --- | --- | --- | --- |
| `market_observations(source_key)` isolado | 0,10 ms (`EXISTS`, tabela com ~1.900 linhas) | 0,03 ms | não criar: sem consulta de produção filtrando só por fonte e ganho irrelevante |
| `b3_selic_rates(day_252)` / `(day_360)` | 0,041 ms (tabela com ~274 linhas) | 0,037 ms | não criar: sem consumidor de produção fora de contrato/testes |
| `focus_expectations` | 0,16 ms; PK já faz `SEARCH` por `indicator` | — | não criar: tabela pequena (~15 linhas) e consulta já usa o índice primário |

A migration 5 adiciona apenas as tabelas de auditoria/cache derivado e a
reconstrução de `b3_selic_rates` para `LegacyCache`, sem novos índices para as
consultas medidas; os índices atuais
(`idx_treasury_sales_date`, `idx_treasury_redemption*_date`,
`idx_treasury_inventory_month(source, mes)`, PK de `market_observations`,
PK de `b3_selic_rates` e PK de `focus_expectations`) atendem as consultas
medidas.

## Limites e segurança

Toda conexão desliga o carregamento de extensões
(`enable_load_extension(False)` e `SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION`
desligado), aplica com sondagem por opção as DBCONFIG suportadas (`DEFENSIVE`,
`TRUSTED_SCHEMA`, `ENABLE_LOAD_EXTENSION`) e os PRAGMAs `trusted_schema=OFF` e
`foreign_keys=ON`. Opções indisponíveis na versão efetiva do SQLite são
registradas no diagnóstico sem impedir a execução.

Limites aplicados via `setlimit` e registrados pelo valor efetivo de `getlimit`:

| Nome | Constante SQLite | Limite |
| --- | --- | --- |
| `SQL_LENGTH` | `SQLITE_LIMIT_SQL_LENGTH` | 1 MB (1.000.000) |
| `LENGTH` | `SQLITE_LIMIT_LENGTH` | 10 MB (10.000.000) |
| `COLUMN` | `SQLITE_LIMIT_COLUMN` | 200 |
| `EXPR_DEPTH` | `SQLITE_LIMIT_EXPR_DEPTH` | 100 |
| `COMPOUND_SELECT` | `SQLITE_LIMIT_COMPOUND_SELECT` | 50 |
| `ATTACHED` | `SQLITE_LIMIT_ATTACHED` | 0 |
| `TRIGGER_DEPTH` | `SQLITE_LIMIT_TRIGGER_DEPTH` | 50 |

Consultas usam parâmetros para valores variáveis; nomes dinâmicos de tabelas,
colunas e ordenações passam por allowlist explícita (`validate_identifier`). Não
há entrada em GUI, CLI, MCP ou configuração que permita executar SQL arbitrário.
Guardas estáticas em `tests/test_architecture.py` proíbem `sqlite3` em
`application`, `sqlite3.connect` fora de `persistence/database.py`,
`enable_load_extension(True)` e SQL dinâmico na persistência fora da allowlist
de migrações; nenhuma superfície de SQL
arbitrário é exposta em GUI, CLI, MCP ou configuração.

Validação de entradas externas antes da persistência:

- Parser do Tesouro: rejeita `Decimal` não finito, fora da escala do campo
  (PU 6 casas; quantidade/valor/valor de estoque 2 casas) ou acima do limite
  int64 escalado, além de payload acima de 25 MB e mais de 250.000 linhas,
  tetos com folga sobre o perfil real (vendas ~7,6 MB/103 mil linhas;
  recompras ~6,6 MB/105 mil linhas). O valor de estoque do BTD é normalizado
  explicitamente para centavos antes de persistir.
- Parser da B3: valida formato/tamanho de `rate` (até 32 caracteres), rejeita
  payload acima de 1 MB e mais de 10.000 linhas/registros.
- Entrada malformada é rejeitada antes de gravar; os arquivos brutos originais
  permanecem fora do banco.

## Diagnóstico

O diagnóstico headless fica em
`src/b3_selic_pre/infrastructure/persistence/diagnostics.py` e é exposto pela
CLI, sempre em JSON e sem aceitar SQL arbitrário:

```bash
b3-selic-pre diagnostico
b3-selic-pre diagnostico-sqlite   # alias
```

A saída inclui `sqlite_version` (`sqlite3.sqlite_version`),
`python_version` (`sys.version`), `options` (disponibilidade e aplicação das
DBCONFIG e PRAGMAs), `limits` (valores efetivos de `getlimit`),
`limit_targets`, `limits_status` e `extensions` (estado do carregamento de
extensões). O diagnóstico não bloqueia a execução por divergência de versão,
não depende de caminhos de desenvolvimento e usa uma conexão em memória (não cria
o banco de produção).

## Portas, repositórios e fábrica

Serviços de aplicação acessam dados persistidos por contratos `Protocol` em
`src/b3_selic_pre/application/<domínio>/ports.py` (`TesouroRepository`,
`MarketRepository`, `ReservesRepository`, `M2Repository`,
`RateHistoryRepository` em `application/selic_pre/ports.py` e o já existente
`HolidayRepository`). As portas de mercado expõem DTOs de observação, estado de
importação e expectativa Focus, com catálogo, leitura por série/fonte/janela/data,
gravação/importação e leitura/gravação de Focus, sem SQL nem `sqlite3`.
`SqliteMarketRepository` (`infrastructure/persistence/repositories/
market_repository.py`) implementa todas com SQL estático e parametrizado.
Implementações pertencem a `infrastructure/persistence/repositories/`; nenhum
SQL vive em `application`/`domain`.

`PersistenceFactory` em `infrastructure/persistence/factory.py` fornece:

- `database`: criação lazy e migração no primeiro acesso;
- injeção de repositórios por `repositories=...`,
  `register_repository(name, repo)` e `repository(name)`;
- `migrations=...` opcional para compor a inicialização em testes.

As fábricas (`build_calendar_services`, `build_market_services`,
`build_reserves_services`, `build_m2_services`, `build_rates_services`)
continuam aceitando `repository=...` e `database=...` para injeção em testes; as fábricas de
mercado, reservas e M2 montam por padrão um `SqliteMarketRepository` lazy
(banco sem inicializar até o uso) e a ponte repository-first, preservando os
composition roots da GUI, CLI e MCP. `build_tesouro_services` monta repositório,
clientes CKAN/BTD, importador, provider de séries e pré-cálculo do Tesouro,
aceitando `repository=...`, `database=...` e adaptadores injetados.
`build_rates_services` (`infrastructure/rates_factory.py`) monta banco lazy,
`SqliteRateRepository`, `RateHistoryImporter`/`RateHistoryBridge`, `DiskCache`,
`CachedB3Client` com repositório injetado e o adaptador repository-first de
leitura do MCP, aceitando `repository=`, `database=`, `cache_dir=` e adaptadores
falsos; `CachedB3Client(cache_dir=...)` sem repositório continua funcionando
apenas com o cache bruto. O MCP continua recebendo serviços já montados pelos
composition roots, agora incluindo os repositórios do Tesouro, de mercado e de
taxas.

## Testes e desenvolvimento local

Os testes headless cobrem migrações, repositórios, retenção/housekeeping,
auditoria, backfill, artefatos legados, backup/restauração, corrupção, rollback e
concorrência sem tocar os dados do usuário. Fluxo mínimo para mudanças de
persistência/consolidação:

```bash
make lint
make complexity
.venv/bin/python3 -m pytest tests/test_persistence_migrations.py \
  tests/test_persistence_backup.py tests/test_persistence_concurrency.py \
  tests/test_persistence_integration.py tests/test_raw_retention.py \
  tests/test_architecture.py tests/test_ui_test_budget.py
make test  # contratos compartilhados / suíte completa
```

Os testes seguem TRIMS (Targeted, Reliable, Informative, Maintainable, Speedy):
um comportamento/invariante por teste, determinísticos e sem rede/relógio real
ou sleeps, nomes e asserções informativos, acoplados apenas aos contratos
suportados com fixtures compartilhadas, headless e rápidos. Testes de
compatibilidade com formatos legados ainda suportados são marcados com
`@pytest.mark.legacy_migration` para revisão periódica e removidos junto com o
código legado quando o suporte terminar:

```bash
.venv/bin/python3 -m pytest -m legacy_migration
```

Para desenvolvimento local, `make install` prepara o `.venv/`; a CLI/GUI pode
ser executada com `.venv/bin/python3 -m b3_selic_pre`. Ao testar migrações,
housekeeping ou restauração de forma destrutiva, aponte `XDG_DATA_HOME` e
`XDG_CACHE_HOME` para um diretório temporário (ou use as cópias temporárias dos
testes) e nunca rode limpeza destrutiva sobre os dados do usuário sem backup
válido. O diagnóstico SQLite está disponível por `b3-selic-pre diagnostico`.

## Fora de escopo e limitações

- Sem endurecimento de permissões de arquivo (`chmod`/ACL); o risco residual em
  ambientes multiusuário com `umask` permissivo é assumido.
- Sem testes executando o binário PyInstaller; o SQLite empacotado pode variar
  por SO/build e o diagnóstico registra capacidade/limites efetivos.
- Os diretórios legados de snapshots analíticos do Tesouro (`tesouro/analytics/`)
  e derivados antigos de reservas/M2/mercado seguem a allowlist e o housekeeping
  seguro com dry-run, lock e TTL, preservando symlinks, corrompidos e arquivos
  modificados; não há migração destrutiva automática, ORM, novas dependências
  nem atualização/recompilação do SQLite.
