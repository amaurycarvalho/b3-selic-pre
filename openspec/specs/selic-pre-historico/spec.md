# selic-pre-historico Specification

## Purpose

Fornecer um repositório local em SQLite para o histórico de taxas SELIC Pré,
com persistência atômica por data, representação decimal exata, rastreabilidade
de origem, retenção histórica e consultas locais por data, intervalo e prazo.

## Requirements

### Requirement: Modelo persistido das taxas SELIC Pré
O sistema SHALL persistir cada taxa em `b3_selic_rates` com `reference_date`,
`day_252`, `day_360`, taxa em representação híbrida (inteiro escalado na
escala 2 + literal original), `source`, `fetched_at` e `ttl_minutes`, com
unicidade por `(reference_date, day_252, day_360)`.

#### Scenario: Curva persistida e recuperada com ordenação determinística
- **WHEN** uma curva com taxas de 2 casas decimais é persistida e lida
- **THEN** as taxas recuperadas SHALL ser exatamente iguais às originais
- **THEN** os registros SHALL ser retornados em ordem crescente de `day_252`

#### Scenario: Unicidade por data e prazo
- **WHEN** a mesma data e o mesmo par `day_252`/`day_360` são gravados novamente
- **THEN** nenhuma linha duplicada SHALL ser criada e o registro SHALL ser atualizado

#### Scenario: Literal original preservado
- **WHEN** uma taxa recebida como `13,65` é persistida e lida
- **THEN** o texto retornado SHALL ser `13,65`, preservando CSV, análise e `taxa_texto`

#### Scenario: Precisão ou valor inválido rejeitado
- **WHEN** uma taxa é não finita, tem mais de 2 casas decimais, tem formato inválido ou excede o limite inteiro
- **THEN** a persistência SHALL rejeitar o valor sem arredondar e sem gravar a data

### Requirement: Substituição atômica por data
O sistema SHALL gravar cada data somente após aquisição e validação completas,
substituindo toda a curva daquela data em uma única transação. Resultados
vazios, parciais ou inválidos SHALL NOT ser gravados nem substituir dados
válidos existentes; falha SHALL reverter a transação e preservar os dados
anteriores.

#### Scenario: Curva completa substitui a data atomicamente
- **WHEN** uma data recebe uma curva completa e validada
- **THEN** as linhas anteriores daquela data SHALL ser substituídas pelas novas em uma única transação

#### Scenario: Resultado vazio ou parcial não sobrescreve
- **WHEN** a aquisição retorna vazio, incompleto ou inválido
- **THEN** nenhuma linha SHALL ser gravada e a curva válida anterior SHALL permanecer intacta

#### Scenario: Falha reverte a transação
- **WHEN** uma escrita falha no meio da transação de uma data
- **THEN** todas as alterações daquela data SHALL ser revertidas

#### Scenario: Escritores concorrentes serializam
- **WHEN** dois processos gravam a mesma data simultaneamente
- **THEN** as escritas SHALL ser serializadas sem duplicar nem corromper dados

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
### Requirement: TTL da data corrente e retenção histórica

O sistema SHALL aplicar expiração TTL somente à data corrente, usando
`fetched_at` e `ttl_minutes`; datas passadas SHALL permanecer válidas. O
repositório SHALL preservar todo o histórico importado mesmo após o housekeeping
remover arquivos brutos antigos. O cache bruto `rates/*.json` SHALL seguir um TTL
de graça de 30 dias contado da persistência verificada no repositório,
configurável, e PODE ser removido após esse prazo sem afetar o histórico
normalizado.

#### Scenario: Data corrente expirada vira miss
- **WHEN** a entrada persistida da data corrente excede o TTL configurado
- **THEN** a leitura SHALL tratá-la como miss e buscar dados atualizados conforme o fluxo normal

#### Scenario: Histórico antigo sobrevive ao housekeeping bruto
- **WHEN** o housekeeping remove arquivos `rates/*.json` antigos
- **THEN** as linhas correspondentes no SQLite SHALL permanecer disponíveis para consulta

#### Scenario: Cache bruto verificado expira após o TTL
- **WHEN** a curva foi persistida com verificação e o TTL de graça passou
- **THEN** o arquivo bruto correspondente pode ser removido
- **THEN** a curva permanece consultável no repositório

#### Scenario: Cache bruto não verificado é preservado
- **WHEN** a persistência falhou ou a curva não existe no repositório
- **THEN** o arquivo bruto não é removido pelo housekeeping

#### Scenario: Retenção do cache bruto inalterada
- **WHEN** o housekeeping do cache bruto é executado
- **THEN** o histórico normalizado permanece inalterado no SQLite
- **THEN** apenas o arquivo bruto verificado expira após o TTL de graça

#### Scenario: Data passada não expira
- **WHEN** uma data anterior à data corrente é lida do repositório
- **THEN** ela SHALL ser considerada válida independentemente da idade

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
### Requirement: Consultas locais por data, intervalo e prazo
O sistema SHALL consultar o repositório por data específica, intervalo de
datas, `day_252`, `day_360`, lista de datas e metadados por data, retornando
curvas ordenadas por prazo e sem requisições externas. Evolução histórica e
amostragem SHALL operar sobre o repositório local preservando a equivalência
com a seleção anterior.

#### Scenario: Consulta por data retorna a curva ordenada
- **WHEN** uma data existente é consultada
- **THEN** a curva completa daquela data SHALL ser retornada ordenada por `day_252`

#### Scenario: Intervalo filtra datas inclusivas
- **WHEN** datas são consultadas por um intervalo inicial e final
- **THEN** somente as datas dentro do intervalo SHALL ser retornadas

#### Scenario: Consulta por prazo específico
- **WHEN** a consulta informa `day_252` ou `day_360`
- **THEN** somente as taxas correspondentes àquele prazo SHALL ser retornadas, com data e origem

#### Scenario: Metadados das datas disponíveis
- **WHEN** a lista de datas é consultada
- **THEN** cada data SHALL expor contagem de registros, `fetched_at` e origem para os consumidores locais

#### Scenario: Evolução e amostragem sem rede
- **WHEN** a janela de evolução ou um estilo de amostragem é selecionado
- **THEN** as curvas SHALL ser selecionadas a partir do repositório local sem requisição de rede e com equivalência à seleção anterior

### Requirement: Isolamento de falha de persistência
Falha de persistência SHALL ser reportada como erro de persistência distinto de
falha de comunicação ou de fonte, preservar o cache bruto e os dados
anteriores, e não SHALL rebaixar um resultado de aquisição já validado; a
leitura SHALL poder usar o cache bruto como fallback.

#### Scenario: Falha de persistência após aquisição bem-sucedida
- **WHEN** a B3 responde e a curva é validada, mas a gravação no SQLite falha
- **THEN** o resultado adquirido SHALL permanecer utilizável a partir do cache bruto
- **THEN** o erro SHALL ser classificado e registrado como falha de persistência, não como falha de fonte

#### Scenario: Dados anteriores preservados
- **WHEN** a gravação de uma data falha
- **THEN** os dados válidos anteriores daquela data SHALL permanecer intactos no repositório

#### Scenario: Fallback de leitura para o cache bruto
- **WHEN** a data não está disponível no repositório e existe cache bruto válido
- **THEN** a leitura SHALL devolver a curva a partir do cache bruto sem acessar a rede
