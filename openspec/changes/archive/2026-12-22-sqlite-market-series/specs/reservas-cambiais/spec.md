# Spec Delta

## ADDED Requirements

### Requirement: Persistência e consulta das reservas via repositório
O sistema SHALL persistir as observações diárias das reservas internacionais (BCB SGS 13621) no repositório local e consultá-las via repositório, preservando valor em US$ milhões, unidade, origem, método e horário de extração, com o cache bruto mantido para auditoria.

#### Scenario: Observações persistidas
- **WHEN** a série de reservas é atualizada
- **THEN** cada observação é persistida com data, valor em US$ milhões, fonte e `fetched_at`
- **THEN** o snapshot bruto permanece no cache

#### Scenario: Consulta local sem rede
- **WHEN** a sub-aba ou a exportação consulta a série local
- **THEN** os dados vêm do repositório
- **THEN** nenhuma requisição de rede é iniciada

#### Scenario: Histórico preservado
- **WHEN** a série é importada do cache bruto com histórico de três anos
- **THEN** todas as observações disponíveis são preservadas no repositório

#### Scenario: Ausência não vira zero
- **WHEN** uma data não possui observação na fonte
- **THEN** nenhuma observação é criada para aquela data
