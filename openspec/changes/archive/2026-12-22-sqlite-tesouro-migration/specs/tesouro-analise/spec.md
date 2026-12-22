# Spec Delta

## MODIFIED Requirements

### Requirement: Cache analítico de 3 anos
As séries analíticas SHALL ser obtidas por consultas ao repositório SQLite
normalizado, com retenção de três anos relativa ao `latest_data_date`. As
consultas SHALL ser somente leitura, sem remover ou alterar os arquivos brutos,
e NÃO SHALL gerar períodos futuros. A atualização das séries SHALL decorrer da
importação incremental das fontes por hash.

#### Scenario: Escrita atômica
- **WHEN** uma origem é substituída no repositório
- **THEN** um leitor concorrente SHALL ver o estado anterior ou o novo, nunca um estado parcial

#### Scenario: Invalidação por fonte
- **WHEN** o hash de uma fonte muda e ela é reimportada
- **THEN** as séries derivadas dessa fonte SHALL refletir os novos dados
- **THEN** as séries das demais fontes SHALL permanecer reutilizáveis

#### Scenario: Housekeeping de 3 anos
- **WHEN** uma série é consultada para um `latest_data_date`
- **THEN** somente períodos a partir de `latest_data_date - 3 anos` SHALL compor o resultado
- **THEN** o corte NÃO SHALL usar o relógio quando a fonte estiver atrasada
- **THEN** nenhum período futuro SHALL ser gerado

#### Scenario: Leitura somente leitura
- **WHEN** as séries analíticas são lidas para exibição
- **THEN** nenhum arquivo bruto SHALL ser removido, renomeado ou alterado
- **THEN** nenhuma requisição de rede SHALL ser feita

### Requirement: Pré-cálculo incremental de séries por fonte
Após um refresh bem-sucedido, o sistema SHALL importar para o repositório as
fontes cujo hash mudou: estoque, vendas e recompras, com cada série derivada
consultando os dados normalizados correspondentes. Fontes cujo conteúdo não
mudou NÃO SHALL ser reimportadas e falha na preparação NÃO SHALL invalidar a
série válida anterior.

#### Scenario: Fonte alterada
- **WHEN** o hash do arquivo bruto de uma fonte muda após o refresh
- **THEN** somente a origem dessa fonte SHALL ser substituída no repositório
- **THEN** as séries das demais fontes SHALL permanecer reutilizáveis

#### Scenario: Conteúdo inalterado
- **WHEN** o refresh recebe `304` ou o arquivo bruto permanece idêntico
- **THEN** nenhuma origem SHALL ser reimportada

#### Scenario: Falha no pré-cálculo
- **WHEN** a importação ou a consulta de uma fonte falha
- **THEN** o refresh SHALL permanecer bem-sucedido
- **THEN** a série válida anterior SHALL continuar legível
- **THEN** nenhuma fonte alternativa ou acesso de rede SHALL ser usado

### Requirement: Séries independentes de janela
As séries SHALL ser obtidas por consultas ao repositório SQLite, no menor bucket
necessário por métrica, para que 14d, 3m, 12m e 3a sejam produzidas por
filtragem e agregação sem novo parse do CSV bruto. O período SHALL permanecer
ancorado na maior data disponível, sem datas futuras.

#### Scenario: Todas as janelas
- **WHEN** o usuário alterna entre 14d, 3m, 12m e 3a
- **THEN** todas as janelas SHALL consultar os mesmos dados normalizados do repositório
- **THEN** nenhum CSV bruto SHALL ser lido ou parseado

#### Scenario: Sem projeção
- **WHEN** uma série é consultada
- **THEN** ela SHALL conter apenas períodos observados
- **THEN** nenhum período futuro SHALL ser gerado

#### Scenario: Leitura somente leitura
- **WHEN** as séries são lidas para exibição
- **THEN** nenhum arquivo SHALL ser removido, renomeado ou alterado
- **THEN** nenhuma requisição de rede SHALL ser feita

### Requirement: Sobreposição BTD na série de estoque
A consulta da série de estoque SHALL considerar os registros do BTD
persistidos no repositório que não existem no CKAN. A série resultante SHALL
usar a maior data disponível entre as duas fontes e SHALL permanecer
independente de janela, sem acesso à rede durante o cálculo ou a leitura.

#### Scenario: Série com mês do BTD
- **WHEN** o repositório contém um mês do BTD ausente no CKAN
- **THEN** a série de estoque SHALL conter esse mês
- **THEN** os percentuais do mês SHALL ser calculados sobre o total dos títulos presentes no BTD
- **THEN** os meses anteriores SHALL permanecer calculados a partir do CKAN

#### Scenario: Sem sobreposição
- **WHEN** não há BTD persistido ou ele não acrescenta meses
- **THEN** a série de estoque SHALL ser idêntica à calculada somente com o CKAN

#### Scenario: Leitura sem rede
- **WHEN** a série de estoque é consultada para exibição
- **THEN** nenhum XLSX ou página do BTD SHALL ser baixado
- **THEN** nenhuma fonte alternativa SHALL ser consultada

### Requirement: Invalidação da série pela sobreposição BTD
A série de estoque SHALL ser atualizada quando o hash do cache normalizado do
BTD mudar, provocando a substituição dessa origem no repositório. Alteração ou
remoção da sobreposição SHALL afetar apenas a série de estoque; demanda e fluxo
NÃO SHALL ser reimportados ou recalculados.

#### Scenario: Sobreposição mudou
- **WHEN** o hash do cache normalizado do BTD muda
- **THEN** a origem BTD SHALL ser reimportada e a série de estoque SHALL refletir os novos dados
- **THEN** os dados de vendas e recompras SHALL permanecer reutilizáveis

#### Scenario: Sobreposição ausente
- **WHEN** não existe BTD persistido nem cache normalizado
- **THEN** a série de estoque SHALL continuar válida usando apenas o CKAN
- **THEN** a ausência do BTD NÃO SHALL invalidar a série indefinidamente

#### Scenario: Retenção de 3 anos
- **WHEN** o mês mais recente vem do BTD
- **THEN** o corte de retenção SHALL ser calculado a partir desse mês
- **THEN** meses fora da retenção NÃO SHALL compor a série

#### Scenario: Housekeeping após refresh
- **WHEN** o refresh do estoque conclui com a sobreposição BTD
- **THEN** a retenção SHALL usar a maior data disponível entre CKAN e BTD
- **THEN** nenhum dado de origem SHALL ser removido antes de a nova origem ser gravada e consultada

## ADDED Requirements

### Requirement: Equivalência com os snapshots analíticos anteriores
As séries obtidas do repositório SHALL ser funcionalmente equivalentes às
geradas pelos snapshots anteriores para estoque, demanda e fluxo, preservando
taxonomia, dimensões, buckets, totais, percentuais, fluxo líquido e retenção de
três anos. Divergências SHALL ficar restritas ao arredondamento explícito do
BTD para centavos, documentado e dentro da tolerância definida.

#### Scenario: Demanda e fluxo equivalentes
- **WHEN** os mesmos registros de vendas e recompras são usados na geração anterior e na consulta ao repositório
- **THEN** os pontos de demanda e fluxo SHALL ser exatamente iguais

#### Scenario: Estoque CKAN equivalente
- **WHEN** os mesmos registros de estoque do CKAN são usados na geração anterior e na consulta ao repositório
- **THEN** os pontos de estoque SHALL ser exatamente iguais

#### Scenario: Estoque com BTD dentro da tolerância
- **WHEN** os meses do BTD sofrem a normalização explícita para centavos
- **THEN** os percentuais de estoque SHALL permanecer dentro da tolerância documentada

#### Scenario: Janelas e cortes preservados
- **WHEN** 14d, 3m, 12m e 3a são aplicadas às mesmas séries
- **THEN** dimensões, buckets, totais e corte de três anos SHALL permanecer iguais
