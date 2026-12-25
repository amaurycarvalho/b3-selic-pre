# Spec Delta

## MODIFIED Requirements

### Requirement: Rastreabilidade de origem e recência
O sistema SHALL registrar por data validada a origem efetiva (`GetList` ou
`GetDownloadFile`), o instante `fetched_at` e o `ttl_minutes` aplicável,
preservando a origem mesmo quando a aquisição usou fallback. Para curvas
importadas de cache legado sem origem comprovável, SHALL registrar a origem
legada explícita, preservando `fetched_at` derivado de `cached_at` e o TTL
válido do arquivo.

#### Scenario: Origem efetiva registrada
- **WHEN** uma data passada é obtida via `GetDownloadFile` ou via fallback `GetList`
- **THEN** a origem efetivamente utilizada SHALL ser registrada na persistência

#### Scenario: Origem legada não é inventada
- **WHEN** uma curva válida é importada de um arquivo legado sem campo de origem
- **THEN** a persistência SHALL registrar origem legada explícita
- **THEN** a origem NÃO SHALL ser inferida como `GetList` ou `GetDownloadFile` sem evidência

#### Scenario: Recência preservada
- **WHEN** a data corrente é persistida com TTL configurado
- **THEN** `fetched_at` e `ttl_minutes` SHALL ser preservados para a verificação de expiração

#### Scenario: Data passada sem expiração
- **WHEN** uma data anterior à data corrente é persistida
- **THEN** ela SHALL ser tratada como válida independentemente da idade

### Requirement: Importação do histórico válido do cache bruto

O sistema SHALL importar do cache bruto, sem rede e sem alterar arquivos,
entradas v2 válidas e entradas legadas estruturalmente válidas para datas
ausentes no SQLite, sem sobrescrever dados existentes. Entradas legadas
inválidas permanecem miss e preservadas; pendências válidas são importadas na
próxima sincronização e o repositório permanece a fonte após a expiração do
bruto.

#### Scenario: Backfill automático no housekeeping
- **WHEN** o housekeeping é executado e existem entradas válidas ainda ausentes do repositório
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
- **WHEN** o cache contém arquivo legado malformado, vazio, com registro inválido ou data conflitante já persistida
- **THEN** ele SHALL ser tratado como miss ou conflito conforme o caso
- **THEN** ele NÃO SHALL ser importado
- **THEN** o arquivo SHALL ser preservado no disco

#### Scenario: Entradas legadas válidas são migradas
- **WHEN** existem arquivos legados com `cached_at`, `ttl_minutes` e registros válidos para datas ausentes
- **THEN** as curvas SHALL ser validadas e importadas com origem legada explícita
- **THEN** os arquivos legados SHALL permanecer inalterados no disco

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
