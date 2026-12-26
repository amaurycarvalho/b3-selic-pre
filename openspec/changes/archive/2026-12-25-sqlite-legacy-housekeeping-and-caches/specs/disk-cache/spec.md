# Spec Delta

## MODIFIED Requirements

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
