# B3 Rate Source

## Purpose

Define como a aplicação escolhe e carrega as taxas referenciais da B3, garantindo que a data corrente use o `GetList`, datas anteriores usem o `GetDownloadFile` e que respostas vazias, parciais ou malformadas não sejam tratadas como dados válidos.

## Requirements

### Requirement: Source selection by date

The system SHALL select the B3 source by reference date. The current date SHALL use `GetList`. Earlier dates SHALL use `GetDownloadFile` first, with `GetList` as fallback after `GetDownloadFile` retries are exhausted by empty responses or transient failures. The same selection SHALL apply to the GUI, the CLI and the multi-date evolution fetch.

#### Scenario: Current date uses GetList
- **WHEN** the requested reference date is the current date
- **THEN** the system fetches the rates using `GetList` and does not call `GetDownloadFile`

#### Scenario: Earlier date uses GetDownloadFile
- **WHEN** the requested reference date is earlier than the current date and the CSV returns valid records
- **THEN** the system returns the CSV records and does not call `GetList`

#### Scenario: Earlier date falls back to GetList after CSV retries
- **WHEN** the requested reference date is earlier than the current date and `GetDownloadFile` remains empty after all retries
- **THEN** the system tries `GetList` for that date

#### Scenario: Earlier date falls back to GetList after a transient failure
- **WHEN** the requested reference date is earlier than the current date and `GetDownloadFile` exhausts its retries because of a timeout or another transient communication failure
- **THEN** the system tries `GetList` for that date

#### Scenario: Data errors do not trigger source fallback
- **WHEN** `GetDownloadFile` returns a malformed CSV or `GetList` returns an invalid schema
- **THEN** the system reports a data error and does not silently switch to the other source

### Requirement: B3 request timeout

The system SHALL apply a 60-second timeout to every B3 request, including `GetList` and `GetDownloadFile`, and SHALL use the same value where source selection builds a request.

#### Scenario: GetList uses the 60-second timeout
- **WHEN** the system requests a page from `GetList`
- **THEN** the HTTP request uses a 60-second timeout

#### Scenario: GetDownloadFile uses the 60-second timeout
- **WHEN** the system downloads a CSV from `GetDownloadFile`
- **THEN** the HTTP request uses a 60-second timeout

### Requirement: Retry of transient communication failures

The system SHALL retry transient network and transport failures up to three attempts for both `GetList` and `GetDownloadFile`. The backoff SHALL be exponential with jitter and bounded by a maximum delay per attempt. Data errors SHALL NOT be retried. Exhausted retries SHALL be reported as a communication failure identifying the date and the source.

#### Scenario: Timeout is retried and succeeds
- **WHEN** a request times out on the first attempt and returns valid data on a later attempt
- **THEN** the system returns the valid data without reporting an error

#### Scenario: Persistent timeout becomes a communication failure
- **WHEN** a request times out on every allowed attempt
- **THEN** the system raises a communication failure after three attempts

#### Scenario: Transient network failure is retried
- **WHEN** a request fails with a transient network exception such as a connection reset or DNS failure
- **THEN** the system retries the request before reporting an error

#### Scenario: Data error is not retried
- **WHEN** the response body is not valid JSON, is not valid base64 CSV, or does not contain the expected fields
- **THEN** the system raises a data error after the first attempt

#### Scenario: Transient retry backoff includes jitter
- **WHEN** an attempt fails with a transient communication error and another attempt will be made
- **THEN** the delay before the next attempt includes a random jitter component and respects the capped exponential backoff

### Requirement: Retry and classification for empty responses

The system SHALL treat an HTTP `200` response with an empty body as a possible transient failure and SHALL retry the request up to six attempts. The backoff between attempts SHALL be exponential with jitter, bounded by a maximum delay per attempt. The retry SHALL apply to both `GetDownloadFile` and `GetList`. Invalid JSON, invalid CSV or an unexpected response schema SHALL NOT be retried. After the retries are exhausted, a persistent empty response SHALL be reported as a communication failure.

#### Scenario: Transient empty response is retried and succeeds
- **WHEN** an endpoint returns an empty body on the first attempt and valid data on a subsequent attempt
- **THEN** the system returns the valid data without reporting an error

#### Scenario: Persistent empty response becomes a communication failure
- **WHEN** an endpoint returns an empty body on every allowed attempt
- **THEN** the system raises a communication failure identifying the date and the source, and does not return an empty result as success

#### Scenario: Invalid payload is a data error
- **WHEN** the response body is not valid JSON, is not valid base64 CSV, or does not contain the expected fields
- **THEN** the system raises a data error and does not retry

#### Scenario: Retry budget is bounded
- **WHEN** an endpoint keeps returning empty bodies
- **THEN** the system stops after six attempts and does not retry indefinitely

#### Scenario: Retry backoff includes jitter
- **WHEN** an attempt fails with an empty body and another attempt will be made
- **THEN** the delay before the next attempt includes a random jitter component and respects the capped exponential backoff

### Requirement: GetList pagination and completeness

The system SHALL read pagination metadata from the `page` object (`pageNumber`, `pageSize`, `totalRecords`, `totalPages`) and SHALL fetch every page from 1 through `totalPages`. An expected page that returns an empty `results` list SHALL be retried. After collecting all pages, the system SHALL compare the number of collected records with `totalRecords` and SHALL fail explicitly when they differ. A page count above the configured maximum SHALL be rejected.

#### Scenario: All pages are fetched
- **WHEN** the first page reports `totalPages` greater than 1
- **THEN** the system fetches pages 1 through `totalPages` and returns the combined records

#### Scenario: Empty expected page is retried
- **WHEN** a page expected to contain records returns an empty `results` list
- **THEN** the system retries that page before declaring the collection complete

#### Scenario: Incomplete collection is rejected
- **WHEN** the collected record count differs from `totalRecords` after the allowed retries
- **THEN** the system raises a communication failure with the expected and collected counts

#### Scenario: Excessive page count is rejected
- **WHEN** `totalPages` exceeds the configured maximum
- **THEN** the system rejects the query without continuing pagination

#### Scenario: Zero records is treated as empty
- **WHEN** `totalRecords` is zero
- **THEN** the system treats the response as empty and applies the empty-response retry policy

### Requirement: CSV parsing

The system SHALL parse `GetDownloadFile` CSV using line splitting that supports both `\n` and `\r\n`, SHALL strip whitespace from every field, and SHALL return rate values without a trailing carriage return. The header line SHALL be ignored and blank lines SHALL be skipped. Every data line SHALL contain the description, business-day, calendar-day and rate columns; malformed lines SHALL produce a data error instead of being silently discarded.

#### Scenario: CRLF CSV is parsed correctly
- **WHEN** the CSV uses `\r\n` line endings
- **THEN** the parsed `rate` values contain no `\r` and the records can be converted to numbers

#### Scenario: Blank lines are ignored
- **WHEN** the CSV contains empty lines between data lines
- **THEN** the system skips them and parses all remaining data lines

#### Scenario: Malformed line raises a data error
- **WHEN** a data line does not contain a valid business-day, calendar-day and rate triple
- **THEN** the system raises a data error and does not return a partial result as success

### Requirement: Datas não úteis não são solicitadas

O sistema SHALL resolver a data de referência e cada alvo da janela de evolução para um dia útil antes de escolher a fonte. Ele NÃO SHALL emitir `GetList` nem `GetDownloadFile` para fim de semana ou feriado. Sem calendário para o ano, aplica somente a regra de fim de semana e informa o estado degradado.

#### Scenario: Feriado na data de referência
- **WHEN** a data informada é feriado e existe calendário para o ano
- **THEN** a data é resolvida para o dia útil anterior antes da escolha da fonte
- **THEN** nenhuma requisição é feita para a data do feriado

#### Scenario: Fim de semana continua não útil
- **WHEN** a data informada cai em sábado ou domingo
- **THEN** a data é resolvida para a sexta-feira anterior antes da escolha da fonte

#### Scenario: Feriado na janela de evolução
- **WHEN** um alvo de 7, 14, 21 ou 28 dias cai em feriado
- **THEN** o alvo é resolvido para o dia útil anterior
- **THEN** nenhuma requisição é feita para a data do feriado

#### Scenario: Calendário indisponível
- **WHEN** não há calendário para o ano e a fonte de feriados falhou
- **THEN** o sistema aplica somente a regra de fim de semana
- **THEN** o estado `calendario_indisponivel` é exposto e a carga continua

### Requirement: Persistência dos registros validados
Após adquirir e validar completamente uma data por `GetList` ou
`GetDownloadFile`, o sistema SHALL gravar o cache bruto e persistir a curva no
repositório local em uma transação por data, sem alterar seleção de fonte,
fallback, paginação, retry ou completude. Resultados vazios, parciais ou
inválidos SHALL NOT ser persistidos nem sobrescrever dados válidos, e falha de
persistência SHALL ser distinta de falha de comunicação.

#### Scenario: Aquisição completa persiste origem e curva
- **WHEN** uma data é adquirida e passa na validação de completude
- **THEN** o cache bruto SHALL ser gravado e a curva SHALL ser persistida no repositório com a origem efetiva e `fetched_at`

#### Scenario: Fallback registra a fonte efetiva
- **WHEN** uma data passada usa o fallback `GetList` após esgotar o `GetDownloadFile`
- **THEN** a origem registrada na persistência SHALL ser `GetList`

#### Scenario: Resultado vazio ou parcial não persiste
- **WHEN** a fonte retorna vazio, coleção incompleta, CSV malformado ou esquema inválido
- **THEN** nenhum registro SHALL ser persistido e a curva válida anterior SHALL permanecer intacta

#### Scenario: Refresh forçado só atualiza com resultado válido
- **WHEN** o chamador usa `force=True` e obtém uma curva completa
- **THEN** o cache bruto e o repositório SHALL ser atualizados
- **WHEN** o refresh forçado falha, fica vazio ou parcial
- **THEN** o cache e a curva válidos anteriores SHALL ser preservados

#### Scenario: Falha de persistência não rebaixa a aquisição
- **WHEN** a aquisição e a gravação do cache bruto têm sucesso, mas a persistência no repositório falha
- **THEN** o erro SHALL ser reportado como falha de persistência, distinta de comunicação
- **THEN** o cache bruto e o resultado adquirido SHALL permanecer utilizáveis

### Requirement: Rótulos de origem preservados
O sistema SHALL preservar a indicação de origem exibida em GUI, CLI e MCP ao
adotar leitura repository-first: `API B3` para `GetList`, `Arquivo oficial B3`
para `GetDownloadFile`, `Histórico B3` para busca histórica e a indicação de
cache quando os dados vierem do repositório local ou do cache bruto.

#### Scenario: Origem da aquisição mantém rótulo
- **WHEN** a curva é adquirida por `GetList` ou `GetDownloadFile`
- **THEN** a indicação exibida SHALL ser `API B3` ou `Arquivo oficial B3`, respectivamente

#### Scenario: Leitura local mantém semântica de cache
- **WHEN** a curva ou a evolução é servida pelo repositório local sem acesso à B3
- **THEN** a indicação de cache SHALL ser preservada nos mesmos fluxos que antes liam o cache bruto
- **THEN** nenhuma requisição de rede SHALL ser disparada por essa leitura
