# monetary-m2 Specification

## Purpose

Oferecer o acompanhamento mensal do agregado monetário M2 (série SGS 27810, com
fallback na SGS 27842), com janelas de 6 meses a 10 anos, nível nominal,
variação de 12 meses e opção de visualização em base 100.

## Requirements

### Requirement: Série mensal do M2 com fonte primária e fallback

O sistema SHALL obter o M2 mensal do BCB SGS 27810 e usar o BCB SGS 27842 como
fallback. Cada data SHALL ter um único ponto; quando as duas fontes tiverem a
mesma data, o valor do 27810 SHALL prevalecer. Cada ponto SHALL registrar data,
valor, origem, unidade (milhares de R$) e horário de extração.

#### Scenario: Primária prevalece

- **WHEN** as séries 27810 e 27842 têm ponto na mesma data
- **THEN** o ponto resultante SHALL usar o valor do 27810
- **THEN** a origem do ponto SHALL indicar o 27810

#### Scenario: Fallback preenche lacuna

- **WHEN** o 27810 não tem ponto em uma data coberta pelo 27842
- **THEN** o ponto SHALL vir do 27842
- **THEN** a origem do ponto SHALL indicar o 27842

#### Scenario: Falha da fonte primária

- **WHEN** a consulta ao 27810 falha e o 27842 responde
- **THEN** a série SHALL usar os pontos do 27842
- **THEN** o status SHALL indicar que a fonte primária está indisponível

#### Scenario: Nenhuma fonte disponível

- **WHEN** nem o 27810 nem o 27842 retornam pontos
- **THEN** o sistema SHALL informar ausência de dados
- **THEN** nenhum ponto SHALL ser inventado

### Requirement: Janelas de acompanhamento

O sistema SHALL oferecer as janelas de 6 meses, 1 ano, 3 anos, 5 anos e 10 anos,
com padrão de 1 ano. A janela SHALL terminar na maior data disponível da série,
não no relógio local.

#### Scenario: Janela padrão

- **WHEN** a aba Monetário é aberta sem escolha anterior
- **THEN** a janela SHALL ser de 1 ano

#### Scenario: Janela de dez anos

- **WHEN** o usuário seleciona 10 anos
- **THEN** a série SHALL cobrir até 120 meses antes da maior data disponível
- **THEN** o histórico desde 2001 SHALL estar disponível

#### Scenario: Janela termina na maior data

- **WHEN** a série tem como maior data um mês fechado anterior ao mês corrente
- **THEN** o início e o fim da janela SHALL ser calculados a partir dessa data

#### Scenario: Troca de janela sem rede

- **WHEN** o usuário troca a janela com a série já carregada em cache
- **THEN** a nova janela SHALL ser exibida sem iniciar requisição de rede

### Requirement: Cache com TTL mensal e retenção de doze anos

O sistema SHALL persistir o snapshot normalizado do M2 em namespace próprio, com
retenção de 12 anos e TTL de 7 dias para o mês corrente. Meses fechados SHALL
ser tratados como imutáveis. A retenção SHALL contar a partir da maior data
disponível, não do relógio local.

#### Scenario: Mês corrente expira em sete dias

- **WHEN** o último ponto cai no mês corrente e o snapshot tem mais de 7 dias
- **THEN** o sistema SHALL revalidar ou buscar a fonte antes de usar o valor

#### Scenario: Mês fechado é imutável

- **WHEN** o último ponto é de um mês já fechado
- **THEN** o snapshot SHALL ser considerado válido independentemente da idade

#### Scenario: Retenção preserva doze anos

- **WHEN** o housekeeping é executado
- **THEN** dados com até 12 anos da maior data disponível SHALL ser preservados
- **THEN** dados mais antigos SHALL ser removidos

#### Scenario: Falha de rede preserva snapshot

- **WHEN** a atualização falha
- **THEN** o snapshot anterior SHALL permanecer válido
- **THEN** a falha SHALL aparecer no status

### Requirement: Busca incremental mensal

O sistema SHALL buscar da fonte apenas o período posterior à última data em
cache, com uma sobreposição configurável para capturar revisões de meses
recentes. A atualização forçada SHALL recarregar a janela retida mesmo que o
cache esteja válido.

#### Scenario: Busca a partir da última data

- **WHEN** o cache termina em um mês e a fonte aceita intervalo
- **THEN** o sistema SHALL solicitar apenas as datas posteriores, com a
  sobreposição configurada

#### Scenario: Sobreposição captura revisão

- **WHEN** a fonte revisa o valor de um mês dentro da sobreposição
- **THEN** o snapshot SHALL refletir o valor revisado

#### Scenario: Atualização forçada

- **WHEN** o usuário solicita ignorar o cache
- **THEN** o sistema SHALL consultar a fonte para a janela retida

### Requirement: Pré-cálculo invalidado por hash

O sistema SHALL executar o pré-cálculo apenas quando o hash canônico dos pares
(data, valor), a origem ou os parâmetros de cálculo mudarem. A gravação SHALL
ser atômica e a falha SHALL preservar o artefato anterior.

#### Scenario: Matriz inalterada

- **WHEN** o hash canônico é igual ao gravado
- **THEN** o pré-cálculo NÃO SHALL ser executado novamente

#### Scenario: Matriz alterada

- **WHEN** um valor, uma data, uma origem ou um parâmetro muda
- **THEN** o pré-cálculo SHALL ser executado
- **THEN** o novo artefato SHALL ser gravado com o novo hash

#### Scenario: Falha no pré-cálculo

- **WHEN** o pré-cálculo falha
- **THEN** o artefato anterior SHALL permanecer válido
- **THEN** a falha SHALL ser registrada sem interromper a atualização principal

### Requirement: Indicadores de nível e variação

O sistema SHALL calcular o nível atual em R$ trilhões, a variação de 12 meses
(YoY), a variação mensal (MoM) e o acumulado desde o início da janela. Os
indicadores SHALL ser determinísticos e tolerar histórico insuficiente.

#### Scenario: Variação de doze meses

- **WHEN** há pelo menos 13 pontos na série
- **THEN** a variação de 12 meses SHALL ser calculada
- **THEN** o resultado SHALL ser expresso em percentual

#### Scenario: Histórico insuficiente

- **WHEN** não há pontos suficientes para uma variação
- **THEN** o indicador correspondente SHALL ser omitido
- **THEN** nenhum valor SHALL ser inventado

#### Scenario: Determinismo

- **WHEN** os indicadores são recalculados com os mesmos dados e parâmetros
- **THEN** o resultado SHALL ser idêntico

### Requirement: Visualização da aba Monetário

A aba `Monetário` SHALL exibir o nível nominal em R$ trilhões como série
principal e a variação de 12 meses como leitura secundária. Um checkbox SHALL
alternar a série para base 100, ancorada no primeiro ponto da janela.

O hover do cursor SHALL identificar a data na posição X mais próxima e exibir os
valores dessa data (M2 e YoY 12m), independentemente da posição Y do cursor.

#### Scenario: Nível nominal é o padrão

- **WHEN** a aba é exibida com o checkbox desmarcado
- **THEN** o eixo principal SHALL mostrar o nível em R$ trilhões
- **THEN** a variação de 12 meses SHALL ser exibida como leitura secundária

#### Scenario: Base 100 ao marcar o checkbox

- **WHEN** o usuário marca o checkbox de base 100
- **THEN** a série SHALL ser normalizada para 100 no primeiro ponto da janela
- **THEN** o eixo SHALL refletir a variação acumulada

#### Scenario: Hover pela posição X

- **WHEN** o cursor está sobre a área do gráfico em uma coluna de data
- **THEN** o tooltip SHALL mostrar o valor do M2 e a YoY 12m daquela data
- **THEN** a proximidade SHALL ser medida no eixo X, não pela distância ao ponto
- **THEN** o tooltip SHALL funcionar tanto sobre o eixo principal quanto sobre o
  eixo secundário

#### Scenario: Janela sem dados

- **WHEN** a janela selecionada não tem pontos
- **THEN** o gráfico SHALL informar ausência de dados
- **THEN** o sistema SHALL orientar a usar `Atualizar`

### Requirement: Atualização e estado da aba Monetário

A aba `Monetário` SHALL ter `Atualizar` próprio, que consulta apenas as fontes
do M2. Em falha, o último artefato válido SHALL permanecer visível. O estado de
janela e do checkbox SHALL ser preservado ao alternar de aba.

#### Scenario: Atualização própria

- **WHEN** o usuário clica em `Atualizar` na aba `Monetário`
- **THEN** apenas as fontes 27810 e 27842 SHALL ser consultadas
- **THEN** o pré-cálculo do M2 SHALL ser disparado após a atualização

#### Scenario: Falha mantém o artefato anterior

- **WHEN** o `Atualizar` falha
- **THEN** o último artefato válido SHALL permanecer visível
- **THEN** a falha SHALL ser exibida na statusbar

#### Scenario: Estado preservado

- **WHEN** o usuário alterna para outra aba e retorna ao `Monetário`
- **THEN** a janela e o checkbox SHALL permanecer como estavam

### Requirement:### Requirement: Persistência do M2 com fonte primária e fallback preservados
O sistema SHALL persistir as observações do M2 por fonte (BCB SGS 27810 e 27842) no repositório local e consultá-las via repositório, preservando ambas as fontes e mantendo a regra de que o 27810 prevalece sobre o 27842 na série efetiva.

#### Scenario: Ambas as fontes persistidas
- **WHEN** as séries 27810 e 27842 são atualizadas
- **THEN** as observações de cada fonte são persistidas separadamente com data, valor, fonte e `fetched_at`
- **THEN** a existência de ambas para a mesma data não é perdida

#### Scenario: Série efetiva preserva a regra de prevalência
- **WHEN** a série efetiva do M2 é consultada
- **THEN** o valor do 27810 prevalece quando as duas fontes têm a mesma data
- **THEN** o valor do 27842 é usado quando o 27810 não cobre a data

#### Scenario: Consulta local sem rede
- **WHEN** a aba Monetário ou a exportação consulta a série local
- **THEN** os dados vêm do repositório
- **THEN** nenhuma requisição de rede é iniciada

#### Scenario: Cache bruto e retenção de doze anos preservados
- **WHEN** a série é importada e consultada
- **THEN** o snapshot bruto e a retenção de doze anos no cache permanecem preservados
