# Spec Delta

## ADDED Requirements

### Requirement: Estoque BTD persistido com proveniência e arredondamento explícito
O sistema SHALL persistir os registros normalizados do BTD no repositório
SQLite, identificados por título agregado e mês, com proveniência da edição e
hashes de conteúdo. O valor de estoque em reais SHALL ser normalizado
explicitamente para centavos (2 casas decimais) antes da persistência, sem
arredondamento implícito, e a importação SHALL usar hash para evitar
reimportação e transação atômica para preservar dados anteriores em erro.

#### Scenario: BTD importado com valores em centavos
- **WHEN** um registro do BTD com ruído de ponto flutuante no valor em reais é importado
- **THEN** o valor persistido SHALL ser o valor monetário arredondado explicitamente para 2 casas

#### Scenario: Proveniência registrada
- **WHEN** o BTD é importado
- **THEN** os metadados SHALL conter mês de referência, publicação, URLs, tamanho e hash do XLSX e hash do arquivo importado

#### Scenario: Conteúdo inalterado
- **WHEN** o cache normalizado do BTD tem o mesmo hash da última importação
- **THEN** o BTD SHALL NOT ser reimportado

#### Scenario: Falha de atualização preserva o BTD anterior
- **WHEN** a atualização ou importação do BTD falha
- **THEN** os registros anteriores do BTD SHALL permanecer disponíveis

### Requirement: Sobreposição BTD consultada via repositório
A consulta de estoque SHALL combinar os registros persistidos do CKAN com os
registros persistidos do BTD, acrescentando apenas meses posteriores ao maior
mês do CKAN, sem substituir nem duplicar meses do CKAN. A ausência ou falha do
BTD NÃO SHALL impedir a leitura do estoque do CKAN.

#### Scenario: BTD acrescenta mês posterior
- **WHEN** o repositório contém um mês do BTD posterior ao maior mês do CKAN
- **THEN** a consulta de estoque SHALL incluir os títulos agregados desse mês e usar a maior data entre as fontes

#### Scenario: Meses coincidentes
- **WHEN** BTD e CKAN contêm o mesmo mês
- **THEN** apenas o valor do CKAN SHALL compor a consulta

#### Scenario: BTD ausente ou com falha
- **WHEN** não há registros do BTD no repositório ou a atualização do BTD falha
- **THEN** a consulta de estoque SHALL continuar usando apenas o CKAN, sem erro bloqueante

#### Scenario: Leitura sem rede
- **WHEN** a sub-aba ou CLI consulta o estoque com o repositório atualizado
- **THEN** nenhum XLSX ou página do BTD SHALL ser baixado

### Requirement: Invalidação apenas da série de estoque pelo BTD
Alteração do hash do BTD SHALL provocar reimportação e nova consulta apenas da
série de estoque, sem reimportar nem recalcular as séries de demanda e fluxo.

#### Scenario: Hash do BTD mudou
- **WHEN** o hash do cache normalizado do BTD muda
- **THEN** a origem BTD SHALL ser substituída e a série de estoque SHALL refletir os novos registros

#### Scenario: Demanda e fluxo preservados
- **WHEN** somente o BTD muda
- **THEN** os dados de vendas e recompras SHALL permanecer reutilizáveis sem reimportação
