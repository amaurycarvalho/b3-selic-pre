# Spec Delta

## ADDED Requirements

### Requirement: Cache bruto preservado com repositório normalizado
O sistema SHALL manter o cache bruto de mercado por fonte como origem de auditoria e reconstrução no diretório de cache, gravando também as observações normalizadas no repositório local; falha de persistência SHALL NOT apagar o cache bruto, e os artefatos derivados pré-calculados SHALL permanecer até que equivalência e desempenho de consultas SQL sejam comprovados.

#### Scenario: Cache bruto permanece após atualização
- **WHEN** uma fonte de mercado é atualizada
- **THEN** o payload bruto é gravado no cache como antes
- **THEN** as observações normalizadas são persistidas no repositório

#### Scenario: Falha de persistência preserva o cache bruto
- **WHEN** a gravação no repositório falha após a fonte responder
- **THEN** o arquivo bruto válido permanece no cache

#### Scenario: Reconstrução a partir do cache bruto
- **WHEN** o repositório está vazio ou desatualizado e há cache bruto válido
- **THEN** as observações são reconstruídas sem rede a partir do cache bruto

#### Scenario: Derivados permanecem nesta fase
- **WHEN** a atualização conclui o pré-cálculo
- **THEN** os artefatos derivados continuam sendo gravados como antes
- **THEN** a remoção ou migração definitiva fica para a fase de consolidação, mediante equivalência e desempenho comprovados
