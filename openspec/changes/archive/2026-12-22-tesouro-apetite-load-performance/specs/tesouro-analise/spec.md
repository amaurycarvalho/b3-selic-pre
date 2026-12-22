# Spec Delta

## ADDED Requirements

### Requirement: Carregamento seletivo e cache de séries por origem
O sistema SHALL construir e reutilizar snapshots analíticos apenas para as
origens necessárias à sub-aba solicitada, indexados pelos hashes das fontes das
quais dependem. Consultas ao repositório SHALL aplicar a janela de retenção de
três anos usando a última data dos metadados quando disponível, preservando os
mesmos pontos, percentuais e períodos da leitura completa.

#### Scenario: Origens restritas por sub-aba

- **WHEN** a série de `Estoque` é solicitada
- **THEN** somente inventário CKAN e BTD SHALL ser lido do repositório
- **WHEN** a série de `Apetite do mercado` é solicitada
- **THEN** somente vendas e recompras SHALL ser lidas do repositório
- **WHEN** a série da `Visão geral` é solicitada
- **THEN** somente estoque e vendas SHALL ser lidos do repositório

#### Scenario: Reutilização por hash

- **WHEN** o mesmo snapshot é solicitado novamente e os hashes das fontes não mudaram
- **THEN** nenhuma nova leitura ou reconstrução de linhas SHALL ocorrer
- **WHEN** o hash de uma fonte muda
- **THEN** somente os snapshots dependentes dessa fonte SHALL ser reconstruídos
- **THEN** os snapshots das demais fontes SHALL permanecer reutilizáveis

#### Scenario: Filtro pela retenção de três anos

- **WHEN** os metadados das fontes informam a última data e o snapshot é construído
- **THEN** a consulta ao repositório SHALL iniciar no corte de três anos desse snapshot
- **THEN** os pontos resultantes SHALL ser equivalentes aos da leitura completa com o mesmo corte

#### Scenario: Disponibilidade sem carregar linhas

- **WHEN** a disponibilidade de uma série é verificada para a primeira exibição
- **THEN** apenas metadados de origem SHALL ser consultados
- **THEN** nenhuma linha de vendas, resgates ou estoque SHALL ser lida para responder à verificação
