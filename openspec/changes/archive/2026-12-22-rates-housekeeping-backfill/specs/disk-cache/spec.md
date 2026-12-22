# Spec Delta: disk-cache

## MODIFIED Requirements

### Requirement: Automatic housekeeping of old cache files

O sistema SHALL importar para o repositório as entradas v2 válidas ainda
ausentes antes de remover arquivos `rates/*.json`, e então remover apenas os
verificados cujo TTL de graça configurável venceu (padrão de 30 dias). A
importação e a limpeza SHALL ocorrer sob o lock de taxas. Falha de importação
SHALL preservar os brutos e impedir a remoção, e a remoção NÃO SHALL apagar
dados do repositório.

#### Scenario: Backfill before removal
- **WHEN** o housekeeping é executado e existem entradas v2 válidas ainda ausentes do repositório
- **THEN** elas SHALL ser importadas e verificadas antes de qualquer remoção
- **THEN** os arquivos recém-importados SHALL permanecer no cache durante o TTL de graça

#### Scenario: Old cache files are removed during load
- **WHEN** o sistema conclui uma carga ou atualização bem-sucedida
- **THEN** arquivos brutos verificados e com TTL de graça vencido são removidos
- **THEN** arquivos recentes ou não verificados são preservados

#### Scenario: Unverified raw file is preserved
- **WHEN** o arquivo bruto não tem curva correspondente persistida ou a importação falhou
- **THEN** o arquivo SHALL NOT ser removido

#### Scenario: Import failure preserves raw files
- **WHEN** a importação automática falha durante o housekeeping
- **THEN** nenhum arquivo bruto SHALL ser removido
- **THEN** a falha SHALL ser registrada sem apagar dados do repositório

#### Scenario: Legacy or invalid entries are preserved
- **WHEN** o cache contém entrada legada, incompleta ou inválida
- **THEN** ela NÃO SHALL ser importada
- **THEN** o arquivo SHALL permanecer inalterado no cache

#### Scenario: max_age_days is configurable
- **WHEN** o sistema é inicializado com um TTL de graça diferente do padrão
- **THEN** o housekeeping usa o valor configurado

#### Scenario: Corrupted filenames are ignored
- **WHEN** um arquivo do cache não segue o padrão de data ou está corrompido
- **THEN** ele é ignorado sem interromper o housekeeping

#### Scenario: Raw removal preserves repository history
- **WHEN** um arquivo `rates/*.json` é removido pelo housekeeping
- **THEN** as curvas e metadados correspondentes permanecem consultáveis no SQLite
