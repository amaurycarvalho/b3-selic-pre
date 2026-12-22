# Persistência local (SQLite)

Visão geral da persistência local do `b3-selic-pre`. A fundação SQLite
(conexão, transações, migrações, backup, codec decimal, segurança, limites,
diagnóstico e fábrica) suporta o domínio Tesouro Direto normalizado, o catálogo
uniforme de séries de mercado (`market_series`), as observações exatas
(`market_observations`), as expectativas Focus (`focus_expectations`) e o estado
de importação incremental (`market_import_state`), além do histórico de taxas
SELIC Pré (`b3_selic_rates`), importados do cache bruto e consultados por
repositório. Os CSVs/JSON de aquisição continuam no cache em arquivo, inclusive
`rates/*.json` como auditoria e fallback; os snapshots JSON analíticos legados do
Tesouro não são mais gravados pelo caminho padrão e os artefatos pré-calculados
de mercado permanecem nesta fase.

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
  market/                    # cache bruto e pré-cálculos de mercado
  calendar/                  # feriados por ano
```

## O que fica no SQLite e o que permanece em arquivos

- **SQLite**: dados normalizados do Tesouro Direto (`source_metadata`,
  `treasury_products`, `treasury_sales`, `treasury_redemptions`,
  `treasury_coupons`, `treasury_maturities`, `treasury_inventory`) e séries
  analíticas derivadas por consulta; séries de mercado (`market_series`,
  `market_observations`), expectativas Focus (`focus_expectations`) e estado
  incremental (`market_import_state`); histórico de taxas SELIC Pré
  (`b3_selic_rates`). O schema é versionado por `PRAGMA user_version`; as
  migrações 1, 2 e 3 são aditivas e o banco é criado de forma lazy na primeira
  operação que precisar de persistência.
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
  migrações mantém `user_version = 3` e preserva os dados existentes.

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
taxas na escala 2. Arquivos legados (sem `schema_version`/`complete`),
incompletos, malformados ou inválidos são tratados como miss, não são
importados e permanecem intactos. A importação preserva a origem, o
`cached_at` como `fetched_at` e o TTL do cache.

`RateHistoryBridge` (`infrastructure/persistence/rates_bridge.py`) reconstrói o
repositório de forma lazy pela assinatura dos arquivos brutos (caminho, tamanho
e `mtime_ns`), sem reimportar a cada leitura. O backfill usa um lock dedicado de
taxas fora de `action.lock`, nunca apaga datas do SQLite ausentes do cache bruto
e não altera o cache bruto; por isso o histórico persistido sobrevive ao
housekeeping de 365 dias dos arquivos antigos. Reimportações idênticas não
reescrevem a curva, e escritas do cliente atualizam a assinatura da ponte.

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
nunca são apagadas nesta fase. As retenções atuais do cache bruto (3 anos para
mercado/reservas, 12 anos para M2) e os artefatos pré-calculados continuam como
antes.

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
`ActionLock` (`BEGIN IMMEDIATE`), mantendo o pré-cálculo e os artefatos
derivados como estão. Falha de persistência é `PersistenceError` (distinta de
`CommunicationError` e de erro de fonte), reverte a transação, preserva os dados
anteriores e o cache bruto, não rebaixa o resultado da aquisição e é reportada
pelo resultado do refresh (`erros_persistencia`/`erro_persistencia`) e em log.
Leitores usam WAL e enxergam dados consistentes; escritores são serializados.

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
de migrações (que cobre a migration 2 de mercado); nenhuma superfície de SQL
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

## Fora de escopo e limitações

- Sem endurecimento de permissões de arquivo (`chmod`/ACL); o risco residual em
  ambientes multiusuário com `umask` permissivo é assumido.
- Sem testes executando o binário PyInstaller; o SQLite empacotado pode variar
  por SO/build e o diagnóstico registra capacidade/limites efetivos.
- Sem remoção física de caches derivados legados (fase 5), remoção automática
  de snapshots JSON antigos, migração destrutiva automática, ORM, novas
  dependências ou atualização/recompilação do SQLite.
