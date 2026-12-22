# Spec Delta: market-data-cache

## MODIFIED Requirements

### Requirement: Housekeeping de três anos

O housekeeping de mercado SHALL remover arquivos brutos já persistidos no SQLite
após um TTL de graça pós-verificação: 30 dias por padrão e 90 dias para M2 e
snapshots mensais. O TTL SHALL ser configurável por domínio/namespace e contado a
partir da persistência verificada/última atualização verificada. Arquivos não
verificados, recentes, corrompidos ou fora do padrão NÃO SHALL ser removidos, e o
histórico normalizado no SQLite SHALL permanecer.

#### Scenario: Dado antigo removido
- **WHEN** um arquivo bruto foi persistido com sucesso, os dados conferem e o TTL de graça passou
- **THEN** ele SHALL ser removido do cache
- **THEN** os dados normalizados continuam no SQLite

#### Scenario: Dado dentro da retenção
- **WHEN** um arquivo bruto está dentro do TTL de graça
- **THEN** ele SHALL ser preservado

#### Scenario: Namespace com retenção própria
- **WHEN** o namespace `m2` usa o TTL de 90 dias
- **THEN** dados recentes dentro da janela são preservados
- **THEN** dados verificados além da janela são removidos

#### Scenario: Referência é a maior data
- **WHEN** o housekeeping é executado
- **THEN** o corte usa o maior instante de persistência/atualização verificada disponível, não o relógio local
- **THEN** um arquivo histórico recém-migrado não é removido imediatamente

#### Scenario: Limpeza não invalida o pré-cálculo
- **WHEN** apenas arquivos brutos fora da janela retida são removidos
- **THEN** o hash canônico dos dados normalizados SHALL permanecer igual
- **THEN** um derivado mantido por justificativa não é invalidado

#### Scenario: Limpeza não apaga o repositório
- **WHEN** apenas arquivos brutos expirados são removidos
- **THEN** observações e expectativas Focus permanecem no SQLite

#### Scenario: Arquivo corrompido
- **WHEN** um arquivo não segue o padrão de data ou está corrompido
- **THEN** ele SHALL ser ignorado sem interromper a limpeza

### Requirement: ### Requirement: Cache bruto preservado com repositório normalizado

O sistema SHALL manter o cache bruto de mercado por fonte como origem de
auditoria e reconstrução enquanto dentro do TTL de graça, gravando também as
observações normalizadas no repositório local; falha de persistência SHALL NOT
apagar o cache bruto, e após a verificação o bruto PODE expirar sem esvaziar o
SQLite.

#### Scenario: Cache bruto permanece após atualização
- **WHEN** uma fonte de mercado é atualizada
- **THEN** o payload bruto é gravado no cache como antes
- **THEN** as observações normalizadas são persistidas no repositório

#### Scenario: Falha de persistência preserva o cache bruto
- **WHEN** a gravação no repositório falha após a fonte responder
- **THEN** o arquivo bruto válido permanece no cache

#### Scenario: Reconstrução a partir do cache bruto
- **WHEN** o repositório está vazio ou desatualizado e há cache bruto válido dentro do TTL
- **THEN** as observações são reconstruídas sem rede a partir do cache bruto

#### Scenario: Derivados permanecem nesta fase
- **WHEN** a atualização conclui o pré-cálculo
- **THEN** artefatos derivados continuam sendo gravados somente se a medição comprovar benefício de desempenho e a equivalência com o caminho SQL
- **THEN** sem essa comprovação eles são removidos e o payload é construído pelo repositório

#### Scenario: Repositório opera sem cache bruto expirado
- **WHEN** o cache bruto já expirou e o repositório contém as observações
- **THEN** as leituras usam o SQLite sem rede
- **THEN** a ausência do bruto não esvazia nem invalida o repositório

## ADDED Requirements

### Requirement: Revisão de artefatos derivados de mercado

O sistema SHALL revisar os artefatos derivados (`derived`/`precomputed` de
mercado, reservas e M2) frente às consultas ao repositório SQLite. Artefatos não
justificados por desempenho mensurável SHALL ser removidos, sem manter duas
representações persistentes do mesmo dado. A revisão SHALL preservar seleção de
fontes, unidades, métodos, defasagem e formatos de saída.

#### Scenario: Remoção com equivalência e desempenho
- **WHEN** o payload construído a partir do SQLite for equivalente e a carga não regredir de forma relevante
- **THEN** o artefato derivado correspondente é removido do fluxo de leitura e escrita
- **THEN** a carga seguinte é construída a partir do repositório

#### Scenario: Manutenção justificada
- **WHEN** o benchmark comprovar ganho relevante para um artefato
- **THEN** o artefato pode ser mantido
- **THEN** a justificativa e a medição são registradas na documentação

#### Scenario: Falha no derivado não perde dados
- **WHEN** a gravação ou leitura de um artefato derivado falha
- **THEN** os dados do repositório e o cache bruto válido permanecem intactos
- **THEN** a operação principal não é interrompida
