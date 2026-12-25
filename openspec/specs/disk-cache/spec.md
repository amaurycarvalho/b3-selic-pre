# Disk Cache

## Purpose
Cache respostas da API B3 em disco para evitar downloads redundantes da mesma data.

## Requirements

### Requirement: Disk cache for B3 API responses
The system SHALL cache B3 API responses on disk so that the same date is not downloaded again.

#### Scenario: Cache hit returns cached data
- **WHEN** the user requests a date that has been previously downloaded and the cache is still valid
- **THEN** the system SHALL return the cached data without making an HTTP request

#### Scenario: Cache miss fetches from B3
- **WHEN** the user requests a date that is not in the cache
- **THEN** the system SHALL download the data from B3, store it in the cache, and return the result

#### Scenario: Cache populated after successful download
- **WHEN** the system successfully downloads data for a date
- **THEN** the system SHALL write the data to the cache for future reuse

### Requirement: TTL for current date only
The system SHALL apply a configurable TTL (Time-To-Live) only to the current date's cached data.

#### Scenario: Past date cache is always valid
- **WHEN** the cache contains data for a past date (before today)
- **THEN** the system SHALL treat it as valid regardless of age

#### Scenario: Today's cache expires after TTL
- **WHEN** the cached data for today is older than the TTL (default: 6 hours)
- **THEN** the system SHALL treat it as expired and re-fetch from B3

#### Scenario: TTL is configurable
- **WHEN** the system is initialized with a custom TTL value
- **THEN** the system SHALL use that value instead of the default 6 hours

### Requirement: Corrupted cache file handling
The system SHALL handle corrupted cache files gracefully.

#### Scenario: Corrupted JSON is deleted and refetched
- **WHEN** a cache file contains invalid JSON
- **THEN** the system SHALL delete the corrupted file, download fresh data from B3, and cache the new response

### Requirement: Force refresh bypasses cache
The system SHALL allow callers to bypass the cache and force a fresh download.

#### Scenario: Force refresh downloads even if cache is valid
- **WHEN** the caller passes `force=True`
- **THEN** the system SHALL skip cache lookup and download directly from B3, updating the cache afterward

### Requirement: Cache directory follows XDG specification
The system SHALL store cache files in an XDG-compliant directory.

#### Scenario: Linux uses XDG_CACHE_HOME
- **WHEN** the system runs on Linux
- **THEN** the cache SHALL be stored at `$XDG_CACHE_HOME/b3-selic-pre/rates/` (fallback: `~/.cache/b3-selic-pre/rates/`)

#### Scenario: Windows uses LOCALAPPDATA
- **WHEN** the system runs on Windows
- **THEN** the cache SHALL be stored at `%LOCALAPPDATA%/b3-selic-pre/cache/rates/`

#### Scenario: macOS uses Caches directory
- **WHEN** the system runs on macOS
- **THEN** the cache SHALL be stored at `~/Library/Caches/b3-selic-pre/rates/`

### Requirement: Automatic housekeeping of old cache files

O sistema SHALL importar para o repositório as entradas v2 válidas ainda
ausentes antes de remover arquivos `rates/*.json`, e então remover apenas os
verificados cujo TTL de graça configurável venceu (padrão de 30 dias). A
importação e a limpeza SHALL ocorrer sob o lock de taxas. Falha de importação
SHALL preservar os brutos e impedir a remoção, e a remoção NÃO SHALL apagar
dados do repositório.

#### Scenario: Backfill before removal
- **WHEN** o housekeeping é executado e existem entradas v2 válidas ainda ausentes do repositório
- **THEN** elas SHALL ser importadas e verificadas antes de qualquer remoção
- **THEN** os arquivos recém-importados SHALL permanecer no cache durante o TTL de graça

#### Scenario: Old cache files are removed during load
- **WHEN** o sistema conclui uma carga ou atualização bem-sucedida
- **THEN** arquivos brutos verificados e com TTL de graça vencido são removidos
- **THEN** arquivos recentes ou não verificados são preservados

#### Scenario: Unverified raw file is preserved
- **WHEN** o arquivo bruto não tem curva correspondente persistida ou a importação falhou
- **THEN** o arquivo SHALL NOT ser removido

#### Scenario: Import failure preserves raw files
- **WHEN** a importação automática falha durante o housekeeping
- **THEN** nenhum arquivo bruto SHALL ser removido
- **THEN** a falha SHALL ser registrada sem apagar dados do repositório

#### Scenario: Legacy or invalid entries are preserved
- **WHEN** o cache contém entrada legada, incompleta ou inválida
- **THEN** ela NÃO SHALL ser importada
- **THEN** o arquivo SHALL permanecer inalterado no cache

#### Scenario: max_age_days is configurable
- **WHEN** o sistema é inicializado com um TTL de graça diferente do padrão
- **THEN** o housekeeping usa o valor configurado

#### Scenario: Corrupted filenames are ignored
- **WHEN** um arquivo do cache não segue o padrão de data ou está corrompido
- **THEN** ele é ignorado sem interromper o housekeeping

#### Scenario: Raw removal preserves repository history
- **WHEN** um arquivo `rates/*.json` é removido pelo housekeeping
- **THEN** as curvas e metadados correspondentes permanecem consultáveis no SQLite

### Requirement: CachedB3Client class
The system SHALL provide a `CachedB3Client` class that wraps B3 fetch functions with caching logic.

#### Scenario: CachedB3Client provides same interface as direct functions
- **WHEN** code uses `CachedB3Client.fetch_reference_rates(date)`
- **THEN** it SHALL return the same result as `b3_client.fetch_reference_rates(date)` with caching applied

#### Scenario: CachedB3Client handles historical fetch with per-date caching
- **WHEN** `CachedB3Client.fetch_historical_rates(base_date)` is called
- **THEN** each date SHALL be checked individually in cache before downloading

#### Scenario: CachedB3Client is used by both CLI and GUI
- **WHEN** the CLI or GUI requests data
- **THEN** they SHALL use `CachedB3Client` instead of calling `b3_client` functions directly

### Requirement: Cache source indicator
The system SHALL indicate whether data was served from cache or fetched from B3.

#### Scenario: Cache source shown in GUI status bar
- **WHEN** data is served from cache
- **THEN** the status bar SHALL display "Cache" followed by the date(s)
- **WHEN** data is fetched from B3
- **THEN** the status bar SHALL display "API B3", "Arquivo oficial B3", or "Histórico B3" accordingly

### Requirement: Only complete, non-empty results are cached

The system SHALL write a cache entry only when the fetched result is non-empty and has passed the completeness validation for its source. An empty result or a partial result SHALL NOT be written to the cache, even when the request used `force=True`.

#### Scenario: Empty result is not cached
- **WHEN** the B3 returns an empty result after all retries
- **THEN** no cache entry is created or updated for that date

#### Scenario: Partial GetList result is not cached
- **WHEN** the collected record count differs from `page.totalRecords`
- **THEN** the partial result is not written to the cache

#### Scenario: Complete result is cached
- **WHEN** the result is non-empty and passes the completeness validation
- **THEN** the result is written to the cache as before

### Requirement: Empty or incomplete cache entries are treated as misses

The system SHALL treat current-schema empty or incomplete cache entries as misses and replace or delete only invalid current-schema entries when fetching again. Legacy entries without completeness metadata SHALL NOT be served as current hits and SHALL NOT be deleted by normal reads; they SHALL remain for legacy migration and auditing.

#### Scenario: Empty cached record list is a miss

- **WHEN** the cache contains an entry whose record list is empty
- **THEN** the system deletes that entry and fetches the date again

#### Scenario: Incomplete cached entry is a miss

- **WHEN** the cache contains an entry marked as incomplete
- **THEN** the system deletes that entry and fetches the date again

#### Scenario: Legacy cache entry is invalidated

- **WHEN** the cache contains an entry without completeness metadata
- **THEN** the system treats it as a miss for current-schema cache use
- **THEN** the entry is NOT deleted by the read or normal fetch path
- **THEN** the entry remains available for legacy migration and auditing

#### Scenario: Force refresh does not persist an empty result

- **WHEN** the caller requests a forced refresh and the fresh result is empty or partial
- **THEN** the previous valid cache entry is not overwritten with the empty or partial result
### Requirement: Current-date results are cached

The system SHALL cache a successful, non-empty result for the current date using the configured TTL. Subsequent requests for the current date within the TTL SHALL be served from the cache without contacting the B3 source. When the current-date cache entry is older than the TTL, the system SHALL discard it and fetch the date again.

#### Scenario: Today's GetList result is cached
- **WHEN** the current date is fetched successfully via `GetList` and the result is complete
- **THEN** the result is written to the cache with the configured TTL

#### Scenario: Next request uses today's cache
- **WHEN** the current date is requested again before the TTL expires
- **THEN** the system returns the cached records and does not call `GetList`

#### Scenario: Expired current-date cache is refreshed
- **WHEN** the current-date cache entry is older than the TTL
- **THEN** the system deletes it and fetches the current date from `GetList` again

### Requirement: Leitura de cache sem mutação

O sistema SHALL oferecer leitura do cache em modo somente leitura. Nesse modo, uma entrada ausente, vencida, corrompida ou incompleta SHALL ser tratada como miss, sem remover, renomear ou alterar o arquivo.

A leitura somente leitura NÃO SHALL acessar a rede nem disparar download.

#### Scenario: Entrada corrompida é miss sem remoção

- **WHEN** um arquivo de cache contém JSON inválido em modo somente leitura
- **THEN** a leitura SHALL devolver miss
- **THEN** o arquivo SHALL permanecer no disco

#### Scenario: Entrada incompleta é miss

- **WHEN** uma entrada não satisfaz os metadados de completude
- **THEN** a leitura SHALL devolver miss
- **THEN** o arquivo NÃO SHALL ser removido

#### Scenario: Leitura não acessa a rede

- **WHEN** uma data não está no cache em modo somente leitura
- **THEN** a leitura SHALL devolver miss
- **THEN** nenhuma requisição SHALL ser feita à B3

### Requirement: Escrita atômica de cache

A gravação de uma entrada de cache SHALL ser atômica. Um leitor concorrente SHALL ver a entrada anterior completa ou a nova entrada completa, nunca um conteúdo parcial.

A escrita atômica SHALL preservar a validação de completude e a política de não gravar resultados vazios ou parciais.

#### Scenario: Leitor concorrente não vê conteúdo parcial

- **WHEN** uma entrada de cache está sendo gravada enquanto outro processo lê a mesma data
- **THEN** o leitor SHALL ver a entrada anterior ou a nova
- **THEN** o leitor NÃO SHALL interpretar a entrada como corrompida por causa da escrita

#### Scenario: Resultado vazio não é gravado

- **WHEN** uma carga termina sem registros
- **THEN** nenhuma entrada de cache SHALL ser criada ou substituída

### Requirement: Histórico de taxas persistido em SQLite

O sistema SHALL usar o repositório SQLite como armazenamento histórico das
taxas SELIC Pré, importando entradas v2 válidas e entradas legadas elegíveis
pelo adaptador de migração sem modificar os arquivos. O cache bruto permanece
como auditoria/fallback; entradas legadas inválidas continuam miss e
preservadas, e o histórico permanece no SQLite após a expiração do bruto.

#### Scenario: Entrada válida é importada para o histórico

- **WHEN** existe uma entrada de cache completa e válida para uma data e ela ainda não está no repositório
- **THEN** a curva SHALL ser importada para o repositório com origem e horário de extração do cache
- **THEN** o arquivo JSON SHALL permanecer no cache bruto

#### Scenario: Entrada legada continua miss

- **WHEN** um arquivo de cache legado não satisfaz a validação estrutural
- **THEN** ele SHALL ser tratado como miss
- **THEN** ele NÃO SHALL ser importado
- **THEN** o arquivo SHALL permanecer inalterado no cache

#### Scenario: Entrada legada válida é importada e preservada

- **WHEN** existe uma entrada legada estruturalmente válida para uma data ausente do repositório
- **THEN** a curva SHALL ser importada pelo adaptador de migração com origem legada explícita
- **THEN** o arquivo legado SHALL permanecer inalterado no cache bruto
- **THEN** a importação SHALL aparecer no relatório de auditoria

#### Scenario: Histórico sobrevive ao housekeeping

- **WHEN** o housekeeping remove um arquivo antigo de `rates/`
- **THEN** a curva correspondente SHALL permanecer consultável no repositório

#### Scenario: Histórico sobrevive à expiração do TTL

- **WHEN** o arquivo bruto verificado é removido após o TTL de graça
- **THEN** a curva correspondente continua no repositório
- **THEN** a leitura da data não acessa a rede

#### Scenario: Cache bruto permanece fora do banco

- **WHEN** os dados são importados ou atualizados
- **THEN** os arquivos brutos SHALL permanecer no diretório de cache, fora do SQLite, enquanto retidos
### Requirement: TTL e refresh forçado com leitura repository-first
O sistema SHALL preservar a política de TTL do cache: somente a data corrente
expira conforme o TTL configurado e datas passadas são válidas
independentemente da idade. O refresh forçado (`force=True`) SHALL ignorar a
leitura repository-first e o cache, atualizando o cache bruto e o repositório
somente quando o resultado for completo e válido.

#### Scenario: Data corrente expirada no repositório
- **WHEN** a data corrente persistida excede o TTL configurado
- **THEN** a leitura SHALL tratá-la como miss e seguir a busca normal na fonte
- **THEN** a data será atualizada no cache bruto e no repositório se o resultado for válido

#### Scenario: Data passada não expira
- **WHEN** uma data anterior à data corrente é lida do repositório
- **THEN** ela SHALL ser considerada válida independentemente da idade

#### Scenario: Refresh forçado válido atualiza cache e repositório
- **WHEN** o chamador usa `force=True` e a fonte retorna uma curva completa
- **THEN** o cache bruto e o repositório SHALL ser atualizados

#### Scenario: Refresh forçado inválido preserva o anterior
- **WHEN** o chamador usa `force=True` e a fonte retorna vazio, parcial ou inválido
- **THEN** a curva válida anterior no cache bruto e no repositório SHALL ser preservada

### Requirement: Leitura repository-first com fallback para o cache bruto
A leitura das taxas SHALL consultar primeiro o repositório local, reconstruindo-o
lazy a partir do cache bruto válido quando necessário. Se o repositório não
tiver a data e houver cache bruto válido, a leitura SHALL usar o cache bruto sem
rede; a leitura somente cache NÃO SHALL criar, alterar ou remover arquivos do
cache bruto.

#### Scenario: Leitura encontra a data no repositório
- **WHEN** a data solicitada existe no repositório local
- **THEN** a curva SHALL ser lida do repositório sem acessar a rede
- **THEN** o cache bruto não SHALL ser modificado

#### Scenario: Fallback para cache bruto válido
- **WHEN** a data não está no repositório e existe entrada válida no cache bruto
- **THEN** a leitura SHALL devolver a curva do cache bruto sem acessar a rede

#### Scenario: Leitura repository-first não cria arquivos
- **WHEN** uma consulta em modo somente cache é executada com repositório vazio e sem cache bruto para a data
- **THEN** a leitura SHALL devolver ausência de dados sem criar, alterar ou remover arquivos

### Requirement: Operação com cache bruto expirado

Quando o arquivo bruto de taxas já não existe por expiração do TTL, o sistema
SHALL continuar usando o repositório SQLite como fonte para consultas, evolução,
amostragem e MCP, sem tratar a ausência como repositório vazio e sem acessar a
rede em modo somente cache.

#### Scenario: Leitura repository-first sem bruto
- **WHEN** a data existe no repositório e o arquivo `rates/*.json` expirou
- **THEN** a leitura retorna a curva do repositório
- **THEN** nenhum arquivo de cache é criado ou exigido

#### Scenario: Modo somente cache sem bruto
- **WHEN** o modo somente cache consulta uma data ausente do repositório e sem arquivo bruto
- **THEN** a leitura informa ausência de dados
- **THEN** nenhuma requisição de rede é feita

### Requirement: Leitura cache-first para exibição de data passada

Para uma data passada, o sistema SHALL permitir a leitura local da curva válida
em cache antes de qualquer tentativa de download, independentemente da idade da
entrada e da janela de 30 dias usada para download. Um acerto de cache SHALL ser
servido sem acesso à rede e sem modificar, remover ou criar arquivos de cache.

#### Scenario: Data passada com cache antigo é servida sem rede

- **WHEN** uma data anterior a hoje possui curva válida em cache há mais de 30 dias
- **THEN** a leitura cache-first SHALL retornar a curva do cache
- **THEN** nenhuma requisição SHALL ser feita à rede

#### Scenario: Data passada sem cache não é fabricada

- **WHEN** uma data anterior a hoje não possui curva válida em cache
- **THEN** a leitura cache-first SHALL informar ausência de dados
- **THEN** arquivos de cache NÃO SHALL ser criados ou alterados

### Requirement: Leitura de cache expirado para fallback

O sistema SHALL oferecer uma leitura de fallback da data corrente que ignore o
TTL, em modo somente leitura, retornando a curva válida mesmo expirada sem
remover, renomear, alterar ou criar arquivos. Essa leitura SHALL consultar o
repositório local e o cache bruto sem acessar a rede e SHALL continuar tratando
entradas ausentes, corrompidas ou incompletas como miss.

#### Scenario: Cache expirado de hoje é retornado

- **WHEN** a data corrente possui curva válida em cache, mas fora do TTL
- **THEN** a leitura de fallback SHALL retornar os registros da curva
- **THEN** o cache bruto SHALL permanecer inalterado no disco

#### Scenario: Fallback para o cache bruto

- **WHEN** o repositório local não retorna a curva expirada de hoje e existe cache bruto válido para essa data
- **THEN** a leitura de fallback SHALL retornar a curva do cache bruto
- **THEN** nenhuma requisição SHALL ser feita à rede

#### Scenario: Entrada ausente ou incompleta é miss sem mutação

- **WHEN** a leitura de fallback consulta uma data sem entrada, com entrada corrompida ou incompleta
- **THEN** a leitura SHALL devolver miss
- **THEN** nenhum arquivo de cache SHALL ser removido, alterado ou criado

#### Scenario: Leitura de fallback não acessa a rede

- **WHEN** a leitura de fallback é solicitada para uma data sem cache válido
- **THEN** nenhuma requisição SHALL ser feita à fonte externa

### Requirement: Consulta da data em cache mais recente anterior

O sistema SHALL consultar, em modo somente leitura, a maior data válida em cache
estritamente anterior a uma data de referência, considerando o repositório local
e o cache bruto e ignorando o TTL. A consulta NÃO SHALL criar, alterar ou remover
arquivos nem acessar a rede; sem data anterior, SHALL informar ausência.

#### Scenario: Retorna a data mais recente anterior

- **WHEN** existem datas válidas em cache antes e depois da data de referência
- **THEN** a consulta SHALL retornar a maior data estritamente anterior à referência
- **THEN** datas posteriores ou iguais à referência NÃO SHALL ser retornadas

#### Scenario: Cache antigo é considerado

- **WHEN** a única data válida em cache anterior à referência tem mais de 30 dias
- **THEN** a consulta SHALL retornar essa data
- **THEN** o limite de 30 dias NÃO SHALL ser aplicado à consulta

#### Scenario: Sem data anterior

- **WHEN** não há data válida em cache estritamente anterior à referência, embora existam datas posteriores
- **THEN** a consulta SHALL informar ausência de data anterior

#### Scenario: Consulta não modifica o cache nem acessa a rede

- **WHEN** a consulta de data anterior é executada
- **THEN** nenhum arquivo de cache SHALL ser criado, alterado ou removido
- **THEN** nenhuma requisição SHALL ser feita à fonte externa
