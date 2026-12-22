# Spec Delta

## ADDED Requirements

### Requirement: Vendas importadas e consultadas via repositório
O sistema SHALL importar as vendas do cache bruto para o repositório SQLite
após validação integral, usando hash para evitar reimportação e transação
atômica para substituir a origem quando o conteúdo mudar. As consultas de
vendas da CLI, MCP e APIs SHALL ler do repositório, preservando filtros,
ordenação, agregação e formatos existentes.

#### Scenario: Venda baixada é importada
- **WHEN** um novo CSV de vendas é baixado, validado e gravado no cache bruto
- **THEN** as vendas SHALL ser importadas para o repositório em uma transação atômica

#### Scenario: Leitura sem rede
- **WHEN** as vendas são consultadas com o repositório atualizado
- **THEN** os registros SHALL ser lidos do repositório sem baixar ou parsear o CSV

#### Scenario: Conteúdo inalterado
- **WHEN** o CSV em cache tem o mesmo hash da última importação
- **THEN** as vendas SHALL NOT ser reimportadas e os dados existentes SHALL permanecer

#### Scenario: Falha de importação preserva o bruto
- **WHEN** a importação falha após o CSV ser gravado no cache
- **THEN** o CSV bruto e as vendas anteriores SHALL ser preservados e o erro SHALL ser de persistência

#### Scenario: Saída existente permanece equivalente
- **WHEN** as vendas importadas são filtradas, agregadas ou formatadas
- **THEN** os resultados SHALL ser equivalentes aos obtidos antes da migração

### Requirement: Precisão decimal e limites de validação das vendas
O parsing de vendas SHALL validar `PU` com até 6 casas decimais e `Quantidade`
e `Valor` com até 2 casas decimais, rejeitando valores não finitos, acima da
escala ou do limite int64. Os tetos de payload e linhas SHALL comportar o volume
real de vendas observado no cache com folga operacional.

#### Scenario: PU com 6 casas
- **WHEN** uma linha de venda contém PU com 6 casas decimais
- **THEN** o valor SHALL ser convertido para `Decimal` exato e aceito

#### Scenario: PU fora da escala
- **WHEN** uma linha de venda contém PU com mais de 6 casas decimais
- **THEN** o parsing SHALL levantar `TesouroDataError`

#### Scenario: Volume real de vendas
- **WHEN** um CSV válido com mais de 100 mil linhas e dentro do teto configurado é validado
- **THEN** o parsing SHALL aceitar todos os registros sem truncamento
