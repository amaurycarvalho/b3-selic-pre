# Spec Delta

## ADDED Requirements

### Requirement: Persistência do M2 com fonte primária e fallback preservados
O sistema SHALL persistir as observações do M2 por fonte (BCB SGS 27810 e 27842) no repositório local e consultá-las via repositório, preservando ambas as fontes e mantendo a regra de que o 27810 prevalece sobre o 27842 na série efetiva.

#### Scenario: Ambas as fontes persistidas
- **WHEN** as séries 27810 e 27842 são atualizadas
- **THEN** as observações de cada fonte são persistidas separadamente com data, valor, fonte e `fetched_at`
- **THEN** a existência de ambas para a mesma data não é perdida

#### Scenario: Série efetiva preserva a regra de prevalência
- **WHEN** a série efetiva do M2 é consultada
- **THEN** o valor do 27810 prevalece quando as duas fontes têm a mesma data
- **THEN** o valor do 27842 é usado quando o 27810 não cobre a data

#### Scenario: Consulta local sem rede
- **WHEN** a aba Monetário ou a exportação consulta a série local
- **THEN** os dados vêm do repositório
- **THEN** nenhuma requisição de rede é iniciada

#### Scenario: Cache bruto e retenção de doze anos preservados
- **WHEN** a série é importada e consultada
- **THEN** o snapshot bruto e a retenção de doze anos no cache permanecem preservados
