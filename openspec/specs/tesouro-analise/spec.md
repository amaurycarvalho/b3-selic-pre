# tesouro-analise Specification

## Purpose

Calcular percentuais normalizados de composição do estoque e de apetite do mercado do Tesouro Direto, com séries temporais e cache analítico, para apoiar a leitura de exposição a SELIC, IPCA, Prefixado e IGP-M.

## Requirements

### Requirement: Taxonomia de indexadores

O sistema SHALL classificar cada `tipo_titulo` em `SELIC`, `IPCA`, `PREFIXADO`, `IGP-M` ou `OUTROS`.

`Tesouro Reserva` SHALL ser `SELIC_RESERVA` e SHALL ser somado em `SELIC` no headline. `Tesouro IPCA+`, `Tesouro IPCA+ com Juros Semestrais`, `Tesouro RendA+` e `Tesouro Educa+` SHALL ser `IPCA`. Títulos desconhecidos SHALL ir para `OUTROS` com aviso, sem descarte silencioso.

#### Scenario: Selic e Reserva

- **WHEN** o título é `Tesouro Selic` ou `Tesouro Reserva`
- **THEN** a família SHALL ser `SELIC`
- **THEN** `Tesouro Reserva` SHALL ter subfamília `SELIC_RESERVA`
- **THEN** o headline SHALL somar Reserva em SELIC

#### Scenario: Famílias de inflação

- **WHEN** o título é `Tesouro IPCA+`, `Tesouro IPCA+ com Juros Semestrais`, `Tesouro RendA+` ou `Tesouro Educa+`
- **THEN** a família SHALL ser `IPCA`

#### Scenario: Prefixado e IGP-M

- **WHEN** o título é `Tesouro Prefixado` ou `Tesouro Prefixado com Juros Semestrais`
- **THEN** a família SHALL ser `PREFIXADO`
- **WHEN** o título é `Tesouro IGPM+ com Juros Semestrais`
- **THEN** a família SHALL ser `IGP-M`

#### Scenario: Título desconhecido

- **WHEN** um `tipo_titulo` não está no registry
- **THEN** a família SHALL ser `OUTROS`
- **THEN** o sistema SHALL registrar um aviso
- **THEN** o título NÃO SHALL ser descartado

### Requirement: Composição percentual do estoque

O sistema SHALL calcular, para um mês consolidado, o percentual de cada família e de cada título sobre o total de `valor_estoque`.

O percentual SHALL ser calculado por valor, não por quantidade. O mês SHALL ser o último disponível. O sistema NÃO SHALL somar `valor_estoque` entre meses.

#### Scenario: Percentual por família

- **WHEN** o estoque de um mês é analisado
- **THEN** cada família SHALL ter `valor_estoque` dividido pelo total do mês
- **THEN** a soma dos percentuais SHALL ser 100% (dentro do arredondamento)

#### Scenario: Percentual por título

- **WHEN** o detalhe por título é solicitado
- **THEN** cada `tipo_titulo` SHALL ter seu percentual sobre o total do mês

#### Scenario: Base é valor

- **WHEN** o percentual é calculado
- **THEN** ele SHALL usar `valor_estoque`
- **THEN** ele NÃO SHALL usar `quantidade` como base principal

#### Scenario: Sem soma entre meses

- **WHEN** mais de um mês está no intervalo
- **THEN** cada mês SHALL ser calculado isoladamente
- **THEN** os valores NÃO SHALL ser somados entre meses

#### Scenario: Total zero

- **WHEN** o total do mês é zero
- **THEN** o sistema SHALL levantar `TesouroDataError`
- **THEN** nenhum percentual SHALL ser produzido

### Requirement: Apetite percentual do mercado

O sistema SHALL calcular o percentual de vendas por família e por título sobre o total de vendas da janela.

As janelas SHALL ser 14 dias, 3 meses, 12 meses e 3 anos, relativas à maior data de liquidação disponível. A base SHALL ser `Valor` das vendas. O percentual SHALL ser rotulado com a janela usada.

#### Scenario: Janela de 14 dias

- **WHEN** a janela é 14 dias
- **THEN** o sistema SHALL somar as vendas dos últimos 14 dias até a maior data disponível
- **THEN** o percentual SHALL ser calculado sobre esse total

#### Scenario: Janelas maiores

- **WHEN** a janela é 3 meses, 12 meses ou 3 anos
- **THEN** o sistema SHALL usar o intervalo correspondente até a maior data disponível

#### Scenario: Percentual por família e por título

- **WHEN** o apetite é calculado
- **THEN** o resultado SHALL conter o percentual por família e por título
- **THEN** a soma dos percentuais SHALL ser 100% (dentro do arredondamento)

#### Scenario: Janela vazia

- **WHEN** não há vendas na janela
- **THEN** o resultado SHALL ser vazio
- **THEN** o sistema NÃO SHALL levantar erro de transporte

### Requirement: Fluxo líquido

O sistema SHALL calcular o fluxo líquido por família e por título como o valor de vendas menos o valor de recompras antecipadas na mesma janela.

Vencimentos e cupons NÃO SHALL compor o fluxo líquido. O fluxo líquido PODE ser negativo.

#### Scenario: Fluxo positivo

- **WHEN** as vendas superam as recompras
- **THEN** o fluxo líquido SHALL ser positivo

#### Scenario: Fluxo negativo

- **WHEN** as recompras superam as vendas
- **THEN** o fluxo líquido SHALL ser negativo

#### Scenario: Vencimentos e cupons fora

- **WHEN** o fluxo líquido é calculado
- **THEN** vencimentos e cupons NÃO SHALL ser subtraídos
- **THEN** apenas recompras antecipadas SHALL entrar no cálculo

### Requirement: Séries temporais normalizadas

O sistema SHALL produzir séries com período, dimensão, chave, métrica, valor e total.

As dimensões SHALL ser família, produto e produto+vencimento. As métricas SHALL incluir percentual de estoque, percentual de demanda e fluxo líquido. Os buckets SHALL ser diário, semanal e mensal. O sistema NÃO SHALL produzir períodos futuros.

#### Scenario: Bucket diário

- **WHEN** a janela é de 14 dias e a fonte é diária
- **THEN** a série SHALL usar buckets diários

#### Scenario: Bucket semanal

- **WHEN** a janela é de 3 meses e a fonte é diária
- **THEN** a série SHALL usar buckets semanais

#### Scenario: Bucket mensal

- **WHEN** a janela é de 12 meses ou 3 anos
- **THEN** a série SHALL usar buckets mensais
- **WHEN** a fonte é o estoque
- **THEN** a série SHALL ser sempre mensal

#### Scenario: Ciclo de vida do título

- **WHEN** um título aparece ou desaparece no período
- **THEN** a série SHALL representar ausência como zero ou lacuna explícita
- **THEN** o sistema NÃO SHALL inventar valores

#### Scenario: Sem projeção

- **WHEN** uma série é gerada
- **THEN** ela SHALL conter apenas períodos com dados observados
- **THEN** o sistema NÃO SHALL gerar períodos futuros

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

### Requirement: Health check da fonte de estoque

O sistema SHALL validar a fonte de estoque antes de usá-la: `success`, recurso CSV, cabeçalho esperado e mês consolidado.

Se o dataset, o recurso ou o cabeçalho estiverem ausentes ou incompatíveis, o sistema SHALL levantar `TesouroDataError` e NÃO SHALL usar fonte alternativa ou scraping. Se o mês mais recente estiver mais de 3 meses atrás do mês corrente, o sistema SHALL registrar aviso.

#### Scenario: Fonte saudável

- **WHEN** o dataset, o CSV e o cabeçalho estão corretos
- **THEN** o sistema SHALL usar o CSV de estoque

#### Scenario: Fonte ausente

- **WHEN** o dataset ou o recurso CSV não existe
- **THEN** o sistema SHALL levantar `TesouroDataError`
- **THEN** nenhum fallback SHALL ser usado

#### Scenario: Schema alterado

- **WHEN** o cabeçalho não corresponde ao esperado
- **THEN** o sistema SHALL levantar `TesouroDataError`
- **THEN** nenhum dado parcial SHALL ser analisado

#### Scenario: Defasagem mensal

- **WHEN** o mês mais recente está mais de 3 meses atrás
- **THEN** o sistema SHALL registrar aviso
- **THEN** o dado SHALL ser tratado como o último disponível

### Requirement: Contrato headless de séries

O processamento, a taxonomia, os percentuais, o fluxo líquido e as séries SHALL residir em `application` e NÃO SHALL importar `presentation`, `infrastructure`, Tkinter, matplotlib ou clientes de rede.

O contrato de séries SHALL ser genérico o suficiente para que a futura change de câmbio adicione séries sem alterar o cálculo do Tesouro.

#### Scenario: Processamento sem display

- **WHEN** um teste exercita a análise
- **THEN** ele SHALL importar apenas módulos de `application` e `domain`
- **THEN** nenhuma janela ou figura SHALL ser criada

#### Scenario: Extensão para câmbio

- **WHEN** uma nova série macro é adicionada
- **THEN** ela SHALL implementar o mesmo contrato de série
- **THEN** o cálculo de composição do Tesouro NÃO SHALL ser alterado

### Requirement: Classificação de erros

O sistema SHALL usar `CommunicationError` para falhas de rede, HTTP, timeout ou corpo parcial e `TesouroDataError` para falha de schema, taxonomia, fonte ausente ou total inválido.

Falhas esperadas SHALL ser registradas em uma linha, sem traceback. Exceções inesperadas SHALL ser registradas com traceback.

#### Scenario: Falha de comunicação

- **WHEN** o download falha por rede ou HTTP
- **THEN** o erro SHALL ser `CommunicationError`
- **THEN** a mensagem de log SHALL ocupar uma única linha

#### Scenario: Falha de dados

- **WHEN** o schema, a taxonomia ou o total é inválido
- **THEN** o erro SHALL ser `TesouroDataError`
- **THEN** o erro NÃO SHALL ser classificado como comunicação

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
