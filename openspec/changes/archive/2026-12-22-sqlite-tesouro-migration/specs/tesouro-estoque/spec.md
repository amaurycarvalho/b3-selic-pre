# Spec Delta

## ADDED Requirements

### Requirement: Estoque persistido e consultado via repositório
O sistema SHALL importar o estoque mensal do CKAN do cache bruto para a tabela
normalizada de estoque do repositório SQLite após validação integral, usando
hash para evitar reimportação e transação atômica para substituir a origem
quando o conteúdo mudar. Filtros, agregação de um único mês e ordenação SHALL
consultar o repositório, preservando o comportamento da CLI, MCP e GUI.

#### Scenario: Estoque baixado é importado
- **WHEN** um CSV de estoque válido é baixado e gravado no cache bruto
- **THEN** os registros mensais SHALL ser importados para o repositório em uma transação atômica

#### Scenario: Leitura sem rede
- **WHEN** o estoque é consultado com o repositório atualizado
- **THEN** os registros SHALL ser lidos do repositório sem baixar ou parsear o CSV

#### Scenario: Conteúdo inalterado
- **WHEN** o CSV de estoque em cache tem o mesmo hash da última importação
- **THEN** o estoque SHALL NOT ser reimportado

#### Scenario: Agregação de um mês
- **WHEN** o estoque de um único mês é agregado por título
- **THEN** a agregação SHALL usar apenas os registros daquele mês e produzir o mesmo resultado de antes

#### Scenario: Falha de importação preserva dados anteriores
- **WHEN** a importação do estoque falha
- **THEN** os registros anteriores e o arquivo bruto SHALL ser preservados

### Requirement: Precisão decimal e limites de validação do estoque
O parsing de estoque SHALL validar `PU` com até 6 casas decimais e `Quantidade`
e `Valor Estoque` com até 2 casas, rejeitando valores não finitos, acima da
escala ou do limite int64. Os tetos de payload e linhas SHALL comportar o volume
real observado com folga.

#### Scenario: PU de estoque com 6 casas
- **WHEN** uma linha de estoque contém PU com 6 casas decimais
- **THEN** o valor SHALL ser convertido para `Decimal` exato e aceito

#### Scenario: Valor de estoque fora da escala
- **WHEN** `Valor Estoque` tem mais de 2 casas decimais
- **THEN** o parsing SHALL levantar `TesouroDataError`

#### Scenario: CSV vazio não importa
- **WHEN** o CSV contém apenas o cabeçalho
- **THEN** o parsing SHALL levantar `TesouroDataError` e nenhum dado SHALL ser importado
