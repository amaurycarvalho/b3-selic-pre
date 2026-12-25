# Spec Delta

## ADDED Requirements

### Requirement: Leitura cache-first para exibição de data passada

Para uma data passada, o sistema SHALL permitir a leitura local da curva válida
em cache antes de qualquer tentativa de download, independentemente da idade da
entrada e da janela de 30 dias usada para download. Um acerto de cache SHALL ser
servido sem acesso à rede e sem modificar, remover ou criar arquivos de cache.

#### Scenario: Data passada com cache antigo é servida sem rede

- **WHEN** uma data anterior a hoje possui curva válida em cache há mais de 30 dias
- **THEN** a leitura cache-first SHALL retornar a curva do cache
- **THEN** nenhuma requisição SHALL ser feita à rede

#### Scenario: Data passada sem cache não é fabricada

- **WHEN** uma data anterior a hoje não possui curva válida em cache
- **THEN** a leitura cache-first SHALL informar ausência de dados
- **THEN** arquivos de cache NÃO SHALL ser criados ou alterados

### Requirement: Leitura de cache expirado para fallback

O sistema SHALL oferecer uma leitura de fallback da data corrente que ignore o
TTL, em modo somente leitura, retornando a curva válida mesmo expirada sem
remover, renomear, alterar ou criar arquivos. Essa leitura SHALL consultar o
repositório local e o cache bruto sem acessar a rede e SHALL continuar tratando
entradas ausentes, corrompidas ou incompletas como miss.

#### Scenario: Cache expirado de hoje é retornado

- **WHEN** a data corrente possui curva válida em cache, mas fora do TTL
- **THEN** a leitura de fallback SHALL retornar os registros da curva
- **THEN** o cache bruto SHALL permanecer inalterado no disco

#### Scenario: Fallback para o cache bruto

- **WHEN** o repositório local não retorna a curva expirada de hoje e existe cache bruto válido para essa data
- **THEN** a leitura de fallback SHALL retornar a curva do cache bruto
- **THEN** nenhuma requisição SHALL ser feita à rede

#### Scenario: Entrada ausente ou incompleta é miss sem mutação

- **WHEN** a leitura de fallback consulta uma data sem entrada, com entrada corrompida ou incompleta
- **THEN** a leitura SHALL devolver miss
- **THEN** nenhum arquivo de cache SHALL ser removido, alterado ou criado

#### Scenario: Leitura de fallback não acessa a rede

- **WHEN** a leitura de fallback é solicitada para uma data sem cache válido
- **THEN** nenhuma requisição SHALL ser feita à fonte externa

### Requirement: Consulta da data em cache mais recente anterior

O sistema SHALL consultar, em modo somente leitura, a maior data válida em cache
estritamente anterior a uma data de referência, considerando o repositório local
e o cache bruto e ignorando o TTL. A consulta NÃO SHALL criar, alterar ou remover
arquivos nem acessar a rede; sem data anterior, SHALL informar ausência.

#### Scenario: Retorna a data mais recente anterior

- **WHEN** existem datas válidas em cache antes e depois da data de referência
- **THEN** a consulta SHALL retornar a maior data estritamente anterior à referência
- **THEN** datas posteriores ou iguais à referência NÃO SHALL ser retornadas

#### Scenario: Cache antigo é considerado

- **WHEN** a única data válida em cache anterior à referência tem mais de 30 dias
- **THEN** a consulta SHALL retornar essa data
- **THEN** o limite de 30 dias NÃO SHALL ser aplicado à consulta

#### Scenario: Sem data anterior

- **WHEN** não há data válida em cache estritamente anterior à referência, embora existam datas posteriores
- **THEN** a consulta SHALL informar ausência de data anterior

#### Scenario: Consulta não modifica o cache nem acessa a rede

- **WHEN** a consulta de data anterior é executada
- **THEN** nenhum arquivo de cache SHALL ser criado, alterado ou removido
- **THEN** nenhuma requisição SHALL ser feita à fonte externa
