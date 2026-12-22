# Spec Delta

## ADDED Requirements

### Requirement: Resgates importados e consultados via repositório
O sistema SHALL importar recompras, cupons e vencimentos do cache bruto para
tabelas normalizadas no repositório SQLite após validação integral, usando hash
para evitar reimportação e transação atômica para substituir cada origem quando
o conteúdo mudar. Filtros, agregações e ordenação da CLI, MCP e APIs SHALL
consultar o repositório mantendo os resultados existentes.

#### Scenario: Cada recurso é importado separadamente
- **WHEN** recompras, cupom ou vencimentos são baixados, validados e gravados no cache bruto
- **THEN** apenas os dados desse recurso SHALL ser substituídos na transação correspondente

#### Scenario: Recompra persistida sem PU
- **WHEN** recompras são importadas
- **THEN** o PU SHALL permanecer nulo e quantidade e valor SHALL ser preservados

#### Scenario: Leitura sem rede
- **WHEN** os resgates são consultados com o repositório atualizado
- **THEN** os registros SHALL ser lidos do repositório sem baixar ou parsear o CSV

#### Scenario: Conteúdo inalterado
- **WHEN** o CSV em cache de um recurso tem o mesmo hash da última importação
- **THEN** aquele recurso SHALL NOT ser reimportado

#### Scenario: Falha de importação preserva dados anteriores
- **WHEN** a importação de um recurso falha
- **THEN** os dados anteriores desse recurso e o arquivo bruto SHALL ser preservados

#### Scenario: Agregação e ordenação equivalentes
- **WHEN** recompras, cupons ou vencimentos são filtrados, agregados ou ordenados
- **THEN** os resultados SHALL ser equivalentes aos obtidos antes da migração

### Requirement: Precisão decimal e limites de validação dos resgates
O parsing de cupom e vencimentos SHALL validar `PU` com até 6 casas decimais e
`Quantidade` e `Valor` com até 2 casas; recompras SHALL validar `Quantidade` e
`Valor` com até 2 casas. Valores não finitos, acima da escala ou do limite
int64 SHALL ser rejeitados, e os tetos de payload/linhas SHALL comportar o
volume real observado com folga.

#### Scenario: PU de cupom e vencimento com 6 casas
- **WHEN** uma linha de cupom ou vencimento contém PU com 6 casas decimais
- **THEN** o valor SHALL ser convertido para `Decimal` exato e aceito

#### Scenario: PU fora da escala
- **WHEN** uma linha de cupom ou vencimento contém PU com mais de 6 casas
- **THEN** o parsing SHALL levantar `TesouroDataError`

#### Scenario: Volume real de recompras
- **WHEN** um CSV de recompras válido com mais de 100 mil linhas e dentro do teto configurado é validado
- **THEN** o parsing SHALL aceitar todos os registros sem truncamento

#### Scenario: Recurso inválido não grava cache
- **WHEN** o CSV de um recurso contém valor inválido ou está vazio
- **THEN** o parsing SHALL levantar `TesouroDataError` e nenhum dado SHALL ser importado
