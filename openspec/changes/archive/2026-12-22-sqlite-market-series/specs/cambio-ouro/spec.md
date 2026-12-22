# Spec Delta

## ADDED Requirements

### Requirement: Persistência de câmbio e ouro via repositório
O sistema SHALL persistir as observações de câmbio e ouro (BCB SGS 1, B3 oficial, futuros DOL e XAU/USD) no repositório local, consultá-las via repositório e derivar o ouro em R$/g das entradas persistidas, preservando as fontes efetivas, unidades e proveniência.

#### Scenario: Fontes de câmbio persistidas
- **WHEN** uma atualização obtém cotações do BCB SGS 1, da B3 oficial ou de futuros DOL
- **THEN** cada observação é persistida com série, data, fonte, unidade e `fetched_at`
- **THEN** o cache bruto correspondente permanece gravado

#### Scenario: Consulta local sem rede
- **WHEN** a série histórica é exibida a partir dos dados locais
- **THEN** ela é lida do repositório
- **THEN** nenhuma requisição de rede é iniciada

#### Scenario: Ouro derivado das entradas persistidas
- **WHEN** o ouro em R$/g é consultado
- **THEN** ele é derivado de XAU/USD e USD/BRL persistidos
- **THEN** a origem e o método `derivado` são preservados

#### Scenario: Defasagem preservada
- **WHEN** a fonte de XAU/USD falha e o último valor válido é reutilizado
- **THEN** o ponto é marcado como `cache_defasado` com a idade do dado

### Requirement: Expectativas Focus de câmbio persistidas
O sistema SHALL persistir as expectativas anuais de câmbio do Focus com data de publicação, ano e indicador de referência, estatísticas e origem, mantendo o cenário do dólar ancorado na publicação mais recente por ano.

#### Scenario: Captura com metadados de publicação
- **WHEN** as expectativas Focus de câmbio são obtidas
- **THEN** data de publicação, indicador e estatísticas são registrados

#### Scenario: Cenário usa a publicação mais recente
- **WHEN** o cenário do dólar é calculado
- **THEN** a mediana usada é a da publicação mais recente do ano de referência
