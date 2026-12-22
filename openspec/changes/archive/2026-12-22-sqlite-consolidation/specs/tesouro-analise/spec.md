# Spec Delta: tesouro-analise

## MODIFIED Requirements

### Requirement: Política de atualização do cache bruto

O cache bruto SHALL permanecer cumulativo e completo enquanto retido, sem poda
durante a aquisição; após a persistência verificada ele PODE expirar conforme o
TTL de graça do domínio sem afetar o histórico normalizado. O TTL SHALL ser de 1
hora para vendas e recompras correntes ou do último dia útil calendário-aware,
6 horas para o histórico desses recursos e 24 horas para estoque, cupom e
vencimentos; uma resposta `304` SHALL reutilizar o cache.

#### Scenario: Dado do dia corrente
- **WHEN** vendas ou recompras contêm o dia corrente
- **THEN** o cache SHALL expirar em 1 hora

#### Scenario: Último dia útil em feriado
- **WHEN** a data corrente é feriado e vendas ou recompras contêm o dia útil anterior
- **THEN** o cache SHALL ser considerado corrente e expirar em 1 hora
- **THEN** o feriado NÃO SHALL reiniciar o TTL de 6 horas

#### Scenario: Dado histórico
- **WHEN** vendas ou recompras não contêm o dia corrente nem o último dia útil
- **THEN** o cache SHALL expirar em 6 horas
- **THEN** as linhas históricas NÃO SHALL ser recarregadas

#### Scenario: Recurso mensal ou eventual
- **WHEN** o recurso é estoque, cupom ou vencimentos
- **THEN** o cache SHALL expirar em 24 horas

#### Scenario: 304 reutiliza
- **WHEN** o servidor responde `304 Not Modified`
- **THEN** o CSV SHALL ser reutilizado
- **THEN** apenas o `checked_at` SHALL ser atualizado

#### Scenario: Expiração após migração verificada
- **WHEN** a origem foi importada com hash compatível e o TTL de graça de 30 dias passou
- **THEN** o arquivo bruto pode ser removido pelo housekeeping
- **THEN** as séries continuam sendo obtidas do SQLite

#### Scenario: Leitura não remove cache bruto
- **WHEN** uma sub-aba lê séries em modo somente cache
- **THEN** nenhum arquivo bruto é removido, renomeado ou alterado

## ADDED Requirements

### Requirement: Séries do Tesouro sem artefatos JSON derivados

O caminho padrão do sistema SHALL obter as séries analíticas do Tesouro Direto
por consultas ao repositório SQLite, sem gravar novos snapshots analíticos JSON
nem depender de artefatos JSON derivados. Arquivos legados desse tipo NÃO SHALL
ser fonte paralela e PODE ser removidos após a migração verificada, preservando
taxonomia, percentuais, fluxo líquido, janelas e retenção de três anos.

#### Scenario: Carga padrão não grava derivado JSON
- **WHEN** uma atualização ou consulta conclui o carregamento de estoque, demanda ou fluxo
- **THEN** nenhum novo snapshot analítico JSON é gravado no caminho padrão
- **THEN** os dados vêm do SQLite normalizado

#### Scenario: Legado ignorado e removível
- **WHEN** existe um snapshot JSON legado de análise do Tesouro
- **THEN** ele não é usado como fonte de verdade
- **THEN** pode ser removido após a migração verificada sem afetar as séries

#### Scenario: Regras financeiras preservadas
- **WHEN** as séries são calculadas sem artefatos JSON derivados
- **THEN** taxonomia, dimensões, buckets, totais, percentuais, fluxo líquido e retenção de três anos permanecem iguais aos contratos existentes

#### Scenario: Sem parse redundante do CSV
- **WHEN** o dado bruto já está persistido com o mesmo hash e a série é consultada
- **THEN** a série é obtida do repositório sem parsear novamente o CSV bruto
