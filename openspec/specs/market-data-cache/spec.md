# market-data-cache Specification

## Purpose
Persistir dados brutos e derivados de mercado com TTL por recência, pré-cálculo invalidado por hash e retenção de três anos.

## Requirements

### Requirement: Cache bruto por fonte e data

O sistema SHALL armazenar o payload bruto de cada fonte de mercado por data ou como snapshot normalizado por fonte, com metadados de esquema, fonte, unidade, hash canônico e horário de extração.

O TTL SHALL variar por recência: 15 a 30 minutos para os últimos 14 dias, 1 a 6 horas para o mês corrente e imutável para datas históricas com mais de um mês. O "último dia útil" usado na recência SHALL considerar fins de semana e feriados.

#### Scenario: Cache recente expira

- **WHEN** um dado dos últimos 14 dias está em cache além do TTL curto
- **THEN** o sistema SHALL revalidar ou buscar novamente a fonte

#### Scenario: Feriado não reinicia o TTL

- **WHEN** a data corrente é feriado e o último dado em cache é do dia útil anterior
- **THEN** o cache SHALL ser considerado corrente e usar o TTL curto
- **THEN** o feriado NÃO SHALL forçar uma revalidação

#### Scenario: Histórico é imutável

- **WHEN** a data em cache tem mais de um mês
- **THEN** o sistema SHALL tratá-la como válida independentemente da idade

#### Scenario: Metadados de origem

- **WHEN** um payload bruto é gravado
- **THEN** ele SHALL conter fonte, unidade, hash canônico, esquema e horário de extração

#### Scenario: Snapshot normalizado

- **WHEN** a fonte retorna uma série em bloco
- **THEN** o sistema PODE gravá-la como um snapshot normalizado por fonte
- **THEN** o hash SHALL ser calculado sobre os pares `(data, valor)`, não sobre os bytes do arquivo

#### Scenario: Cache ausente

- **WHEN** não há entrada para a data solicitada
- **THEN** o sistema SHALL buscar a fonte quando a operação permitir rede
- **THEN** uma leitura somente de cache SHALL informar ausência de dados

### Requirement: Busca incremental

O sistema SHALL buscar apenas o período ausente a partir da última data em cache, quando a fonte suportar intervalo.

A busca SHALL incluir uma sobreposição configurável de dias úteis para capturar revisões de valores recentes. A busca completa SHALL ocorrer apenas em atualização forçada, mudança de esquema ou lacuna de cobertura detectada.

#### Scenario: Busca a partir da última data

- **WHEN** o cache termina em uma data e a fonte aceita intervalo
- **THEN** o sistema SHALL solicitar somente as datas posteriores, com a sobreposição configurada

#### Scenario: Revisão de valor recente

- **WHEN** a fonte revisa o valor de um dia dentro da sobreposição
- **THEN** o snapshot SHALL refletir o valor revisado

#### Scenario: Lacuna de cobertura

- **WHEN** o cache não cobre o início da janela solicitada
- **THEN** o sistema SHALL buscar a lacuna
- **THEN** a lacuna SHALL ser registrada no status

#### Scenario: Atualização forçada

- **WHEN** o usuário solicita ignorar o cache
- **THEN** o sistema SHALL consultar a fonte mesmo que o cache esteja válido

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
### Requirement: Pré-cálculo invalidado por hash

O sistema SHALL executar o pré-cálculo após a atualização somente quando o hash canônico da matriz de origem ou os parâmetros de cálculo forem diferentes do hash gravado.

Para fontes com retenção, o hash SHALL considerar apenas a janela retida. A gravação do pré-cálculo SHALL ser atômica e protegida por lock, sem deixar artefato parcial visível.

#### Scenario: Matriz inalterada

- **WHEN** o hash canônico é igual ao gravado
- **THEN** o pré-cálculo NÃO SHALL ser executado novamente

#### Scenario: Matriz alterada

- **WHEN** qualquer fonte da matriz muda
- **THEN** o pré-cálculo SHALL ser executado
- **THEN** o novo hash SHALL ser gravado com o artefato

#### Scenario: Limpeza fora da janela

- **WHEN** apenas dados fora da janela retida são removidos
- **THEN** o hash canônico SHALL permanecer igual
- **THEN** o pré-cálculo NÃO SHALL ser executado novamente

#### Scenario: Execução concorrente

- **WHEN** duas atualizações tentam pré-calcular ao mesmo tempo
- **THEN** o lock SHALL serializar a execução
- **THEN** apenas um artefato consistente SHALL ficar visível

#### Scenario: Falha no pré-cálculo

- **WHEN** o pré-cálculo falha
- **THEN** o artefato anterior SHALL permanecer válido
- **THEN** a falha SHALL ser registrada sem interromper a atualização principal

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

### Requirement: Proveniência e defasagem

O sistema SHALL persistir a origem, o método e o horário de extração de cada série e de cada ponto que possa ser exibido.

Quando um ponto reutiliza valor antigo por falha de fonte, o sistema SHALL marcá-lo como `cache_defasado` e expor a idade do dado.

#### Scenario: Ponto derivado

- **WHEN** o ouro é calculado a partir de XAU/USD e USD/BRL
- **THEN** o método SHALL ser registrado como `derivado`
- **THEN** as fontes de entrada SHALL ser registradas

#### Scenario: Ponto defasado

- **WHEN** o último valor válido é reutilizado
- **THEN** o ponto SHALL ser marcado como `cache_defasado`
- **THEN** a idade do dado SHALL estar disponível

### Requirement: Integridade do cache

O sistema SHALL gravar entradas de cache de forma atômica e NÃO SHALL persistir resultados vazios ou parciais.

Uma leitura somente de cache NÃO SHALL remover, corrigir ou criar arquivos.

#### Scenario: Escrita atômica

- **WHEN** uma entrada é gravada
- **THEN** nenhum arquivo parcial SHALL ficar visível para leitores concorrentes

#### Scenario: Resultado vazio

- **WHEN** a fonte retorna resultado vazio ou incompleto
- **THEN** o cache NÃO SHALL ser atualizado

#### Scenario: Entrada corrompida

- **WHEN** uma entrada de cache está corrompida
- **THEN** o sistema SHALL descartá-la ao gravar novamente

#### Scenario: Leitura somente de cache

- **WHEN** a operação é somente leitura
- **THEN** o sistema NÃO SHALL modificar o diretório de cache

### Requirement: Data esperada do artefato de mercado

O sistema SHALL comparar a maior data disponível do artefato de mercado com o último dia útil esperado, calculado pelo calendário. A ausência de dado em fim de semana ou feriado NÃO SHALL ser tratada como defasagem. Sem calendário para o ano, aplica-se apenas a regra de fim de semana.

#### Scenario: Feriado não gera defasagem
- **WHEN** o último dado disponível é o dia útil anterior a um feriado
- **THEN** o artefato NÃO SHALL ser marcado como defasado

#### Scenario: Dia útil ausente gera defasagem
- **WHEN** o último dia útil esperado é posterior à maior data disponível
- **THEN** o artefato SHALL ser marcado como defasado

#### Scenario: Calendário indisponível
- **WHEN** não há calendário para o ano da data esperada
- **THEN** o sistema SHALL usar apenas a regra de fim de semana
- **THEN** SHALL expor o estado `calendario_indisponivel`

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
