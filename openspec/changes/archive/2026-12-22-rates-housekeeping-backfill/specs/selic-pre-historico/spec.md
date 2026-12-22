# Spec Delta: selic-pre-historico

## MODIFIED Requirements

### Requirement: Importação do histórico válido do cache bruto

O sistema SHALL importar as entradas v2 válidas e completas do cache bruto sem
acessar a rede e sem modificar os arquivos, tanto na reconstrução lazy quanto no
housekeeping. Entradas legadas, incompletas ou inválidas NÃO SHALL ser
importadas nem apagadas. A gravação de uma curva NÃO SHALL marcar todo o cache
como sincronizado; pendências v2 SHALL ser importadas na próxima sincronização
ou leitura repository-first. Após a expiração do bruto, o repositório permanece
a fonte.

#### Scenario: Backfill automático no housekeeping
- **WHEN** o housekeeping é executado e existem entradas v2 válidas ainda ausentes do repositório
- **THEN** as curvas pendentes SHALL ser importadas com origem e `fetched_at` do cache
- **THEN** os arquivos SHALL permanecer inalterados até o TTL de graça vencer

#### Scenario: Escrita não oculta pendências
- **WHEN** uma curva é gravada e o cache bruto contém outras entradas v2 válidas ainda não importadas
- **THEN** a próxima sincronização ou leitura repository-first SHALL importar as pendentes
- **THEN** o histórico pendente NÃO SHALL depender de backfill manual

#### Scenario: Housekeeping repetido não renova o TTL
- **WHEN** o housekeeping é executado novamente sem mudança no cache bruto
- **THEN** entradas já verificadas NÃO SHALL ser reimportadas
- **THEN** o instante de verificação existente SHALL ser preservado

#### Scenario: Entradas válidas são importadas
- **WHEN** o repositório está vazio e existem entradas `schema_version` 2 completas no cache
- **THEN** as curvas válidas SHALL ser importadas com origem e `fetched_at` do cache
- **THEN** os arquivos brutos SHALL permanecer inalterados durante a importação

#### Scenario: Entradas legadas não são ressuscitadas
- **WHEN** o cache contém arquivo sem metadados de completude ou com esquema legado
- **THEN** ele SHALL ser tratado como miss, não importado e preservado no disco

#### Scenario: Reconstrução lazy a partir do cache bruto
- **WHEN** o repositório está vazio ou o cache bruto mudou e o bruto está disponível
- **THEN** o histórico SHALL ser reconstruído a partir dos arquivos válidos sem requisição de rede
- **THEN** datas já persistidas que não existem mais no cache bruto SHALL ser preservadas

#### Scenario: Reconstrução não altera o cache
- **WHEN** a reconstrução lazy é executada em modo de leitura
- **THEN** nenhum arquivo de `rates/` SHALL ser criado, alterado ou removido

#### Scenario: Bruto expirado não é recriado nem apaga o histórico
- **WHEN** o cache bruto não existe mais após o TTL e o repositório contém o histórico
- **THEN** a leitura usa o repositório sem acessar a rede
- **THEN** nenhum arquivo de cache é recriado e nenhuma curva é apagada

#### Scenario: Reconstrução lazy não esvazia o repositório
- **WHEN** o cache bruto não tem arquivos válidos para uma data já persistida
- **THEN** a data e seus registros SHALL permanecer no SQLite
