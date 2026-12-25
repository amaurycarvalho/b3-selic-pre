# Spec Delta

## MODIFIED Requirements

### Requirement: Cache derivado por buckets

O sistema SHALL armazenar o payload derivado de mercado (séries por buckets,
indicadores e cenário) em tabela dedicada do SQLite, separado do cache bruto e
das observações normalizadas. A chave SHALL combinar o estado normalizado do
repositório para as fontes aplicáveis, os parâmetros de resolução, os parâmetros
de projeção e a versão do esquema.

#### Scenario: Reutilização do derivado

- **WHEN** o estado normalizado das fontes e os parâmetros não mudaram
- **THEN** o sistema SHALL reutilizar o derivado persistido no SQLite
- **THEN** o payload SHALL permanecer disponível mesmo após a expiração dos arquivos brutos

#### Scenario: Parâmetro alterado

- **WHEN** a resolução ou um parâmetro de projeção muda
- **THEN** o sistema SHALL tratar o derivado como ausente
- **THEN** um novo derivado SHALL ser calculado e persistido

#### Scenario: Versão de esquema alterada

- **WHEN** a versão do esquema do cache muda
- **THEN** os derivados antigos NÃO SHALL ser reutilizados

#### Scenario: Payload corrompido ou divergente

- **WHEN** o payload persistido não supera a validação de estrutura ou checksum
- **THEN** o sistema SHALL tratar o cache como miss
- **THEN** o cálculo SHALL ser refeito a partir do repositório sem acessar a rede

#### Scenario: Chave não depende de arquivo bruto

- **WHEN** o cache bruto expirou, mas o repositório SQLite e os parâmetros permanecem os mesmos
- **THEN** a chave do cache derivado SHALL permanecer estável
- **THEN** o payload SHALL ser encontrado sem depender da existência de `market/raw/` ou `ouro_derivado`

## ADDED Requirements

### Requirement: Remoção de artefatos derivados legados de mercado

O sistema SHALL derivar a série de ouro em R$/g na leitura a partir das séries
persistidas de XAU/USD e USD/BRL e NÃO SHALL gravar novos arquivos de
`ouro_derivado` no fluxo normal. Artefatos derivados legados de mercado,
reservas e M2 SHALL ser ignorados pelo caminho normal e preservados até que o
housekeeping verifique o equivalente normalizado no SQLite e o prazo de graça.

#### Scenario: Atualização não grava ouro derivado em arquivo

- **WHEN** o refresh de mercado conclui com XAU/USD e USD/BRL persistidos
- **THEN** o payload de ouro SHALL ser derivado do repositório na leitura
- **THEN** nenhum novo arquivo `ouro_derivado` SHALL ser criado

#### Scenario: Diretórios derivados legados são ignorados

- **WHEN** existem artefatos legados em `market/derived`, `market/reservas/precomputed` ou `market/m2/precomputed`
- **THEN** a leitura normal de mercado, reservas e M2 NÃO SHALL depender desses arquivos
- **THEN** o relatório de migração SHALL indicar a elegibilidade ou o motivo de preservação

#### Scenario: Base ainda não migrada mantém compatibilidade somente leitura

- **WHEN** uma base legada ainda não possui as séries normalizadas necessárias
- **THEN** a leitura de compatibilidade PODE usar o artefato legado em modo somente leitura
- **THEN** o refresh e o caminho normal NÃO SHALL criar novos artefatos legados
