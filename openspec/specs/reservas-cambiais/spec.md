# reservas-cambiais Specification

## Purpose

Oferecer a evolução do estoque de reservas internacionais brasileiras em dólares, com cache local rápido e um sinal determinístico de aumento ou deterioração.

## Requirements

### Requirement: Série histórica de reservas

O sistema SHALL disponibilizar a série diária das reservas internacionais brasileiras em dólares, obtida da série oficial BCB SGS 13621 (conceito de liquidez), com janela padrão de 12 meses e opção de 3 anos.

Cada ponto SHALL conter data, valor em US$ milhões, unidade, origem, método e horário de extração.

#### Scenario: Série disponível

- **WHEN** o cache contém a série de reservas
- **THEN** a resposta SHALL cobrir a janela solicitada
- **THEN** cada ponto SHALL conter data, valor em US$ milhões e unidade

#### Scenario: Janela de três anos

- **WHEN** o usuário seleciona a janela de 3 anos
- **THEN** a série SHALL cobrir até 36 meses anteriores à maior data disponível

#### Scenario: Proveniência do ponto

- **WHEN** um ponto é emitido
- **THEN** ele SHALL conter origem `BCB SGS 13621`, método, unidade e horário de extração

#### Scenario: Sem dados em cache

- **WHEN** não há série em cache
- **THEN** o sistema SHALL informar ausência de dados e orientar a atualização
- **THEN** nenhuma chamada de rede SHALL ser iniciada automaticamente

### Requirement: Cache bruto e TTL por recência

O sistema SHALL persistir um snapshot normalizado da série bruta por fonte, com metadados de esquema, fonte, unidade, hash canônico e horário de extração.

O TTL SHALL ser de 15 a 30 minutos para o último dia útil, de 1 a 6 horas para o mês corrente e imutável para datas históricas com mais de um mês. O "último dia útil" SHALL considerar fins de semana e feriados.

#### Scenario: Cache recente expira

- **WHEN** o último dia útil está em cache além do TTL curto
- **THEN** o sistema SHALL revalidar ou buscar a fonte antes de usar o valor

#### Scenario: Feriado não reinicia o TTL

- **WHEN** a data corrente é feriado e o último dado em cache é do dia útil anterior
- **THEN** o snapshot SHALL ser considerado corrente
- **THEN** o feriado NÃO SHALL forçar uma revalidação

#### Scenario: Histórico imutável

- **WHEN** a data em cache tem mais de um mês
- **THEN** o sistema SHALL tratá-la como válida independentemente da idade

#### Scenario: Leitura somente de cache

- **WHEN** a operação é somente leitura
- **THEN** o sistema NÃO SHALL criar, alterar ou remover arquivos de cache

### Requirement: Busca incremental com revisões

O sistema SHALL buscar apenas o período ausente a partir da última data em cache, com uma sobreposição configurável de dias úteis para capturar revisões de valores recentes. A contagem da sobreposição SHALL usar o calendário de dias úteis.

A atualização forçada SHALL recarregar a janela retida mesmo que o cache esteja válido.

#### Scenario: Busca a partir da última data

- **WHEN** o cache termina em uma data e a fonte aceita intervalo
- **THEN** o sistema SHALL solicitar apenas as datas posteriores, com a sobreposição configurada

#### Scenario: Sobreposição atravessa feriado

- **WHEN** a sobreposição de 5 dias úteis encontra um feriado
- **THEN** o sistema SHALL recuar até completar 5 dias úteis
- **THEN** NÃO SHALL contar o feriado como dia útil

#### Scenario: Revisão de valor recente

- **WHEN** a fonte revisa o valor de um dia dentro da sobreposição
- **THEN** o snapshot SHALL refletir o valor revisado

#### Scenario: Atualização forçada

- **WHEN** o usuário solicita ignorar o cache
- **THEN** o sistema SHALL consultar a fonte para a janela retida

#### Scenario: Falha de rede

- **WHEN** a fonte falha durante a atualização
- **THEN** o snapshot anterior SHALL permanecer válido
- **THEN** a falha SHALL ser identificada no status

### Requirement: Pré-cálculo invalidado por hash

O sistema SHALL executar o pré-cálculo após o `Atualizar` somente quando o hash canônico dos pares `(data, valor)` ou os parâmetros de cálculo mudarem.

A gravação SHALL ser atômica e protegida por lock, e a falha SHALL preservar o artefato anterior.

#### Scenario: Matriz inalterada

- **WHEN** o hash canônico é igual ao gravado
- **THEN** o pré-cálculo NÃO SHALL ser executado novamente

#### Scenario: Matriz alterada

- **WHEN** um valor, uma data ou um parâmetro muda
- **THEN** o pré-cálculo SHALL ser executado
- **THEN** o novo artefato SHALL ser gravado com o novo hash

#### Scenario: Execução concorrente

- **WHEN** duas atualizações tentam pré-calcular ao mesmo tempo
- **THEN** o lock SHALL serializar a execução
- **THEN** apenas um artefato consistente SHALL ficar visível

#### Scenario: Falha no pré-cálculo

- **WHEN** o pré-cálculo falha
- **THEN** o artefato anterior SHALL permanecer válido
- **THEN** a falha SHALL ser registrada sem interromper a atualização principal

### Requirement: Housekeeping de três anos

O sistema SHALL remover do cache de reservas os dados anteriores a três anos, contados a partir da maior data disponível, sem interromper a limpeza por arquivo corrompido.

O hash do pré-cálculo SHALL considerar apenas a janela retida, para que a remoção de dados expirados não invalide o artefato.

#### Scenario: Dado antigo removido

- **WHEN** um dado tem mais de três anos em relação à maior data disponível
- **THEN** ele SHALL ser removido do cache

#### Scenario: Dado dentro da retenção

- **WHEN** um dado tem três anos ou menos
- **THEN** ele SHALL ser preservado

#### Scenario: Referência é a maior data

- **WHEN** o housekeeping é executado
- **THEN** o corte SHALL usar a maior data disponível, não o relógio local

#### Scenario: Limpeza não invalida o pré-cálculo

- **WHEN** apenas dados fora da janela retida são removidos
- **THEN** o hash canônico SHALL permanecer igual
- **THEN** o pré-cálculo NÃO SHALL ser executado novamente

#### Scenario: Arquivo corrompido

- **WHEN** um arquivo não segue o padrão de data ou está corrompido
- **THEN** ele SHALL ser ignorado sem interromper a limpeza

### Requirement: Indicadores de deterioração

O sistema SHALL calcular nível atual, variações de 1, 3 e 12 meses, tendência de 90 dias, drawdown de 12 meses e posição na faixa de 12 meses.

O sistema SHALL classificar o regime como `aumento`, `estavel` ou `deterioracao` por regra determinística com limiares configuráveis.

#### Scenario: Regime de aumento

- **WHEN** a variação de 3 meses é positiva acima do limiar e o nível está acima da média de 90 dias
- **THEN** o regime SHALL ser `aumento`

#### Scenario: Regime de deterioração

- **WHEN** a variação de 3 meses é negativa abaixo do limiar e o drawdown de 12 meses cruza o limiar
- **THEN** o regime SHALL ser `deterioracao`

#### Scenario: Regime estável

- **WHEN** nenhum limiar de aumento ou deterioração é atingido
- **THEN** o regime SHALL ser `estavel`

#### Scenario: Histórico insuficiente

- **WHEN** não há histórico suficiente para uma métrica
- **THEN** apenas essa métrica SHALL ser omitida
- **THEN** as demais SHALL continuar disponíveis

#### Scenario: Determinismo

- **WHEN** os indicadores são recalculados com os mesmos dados e parâmetros
- **THEN** o resultado SHALL ser idêntico

### Requirement: Visualização da evolução

A sub-aba `Reservas Internacionais` SHALL exibir a série em gráfico de linha, com janela de 12 meses ou 3 anos, médias móveis, selo de regime e aviso de defasagem.

O gráfico NÃO SHALL acessar a rede na construção e SHALL orientar a atualização quando não houver dados. O aviso de defasagem SHALL comparar a maior data disponível com o último dia útil esperado.

#### Scenario: Janela de 12 meses

- **WHEN** a sub-aba é exibida com a janela padrão
- **THEN** o gráfico SHALL cobrir os 12 meses anteriores à maior data disponível

#### Scenario: Janela de 3 anos

- **WHEN** o usuário seleciona a janela de 3 anos
- **THEN** o gráfico SHALL cobrir até 36 meses anteriores à maior data disponível

#### Scenario: Selo de regime

- **WHEN** os indicadores estão disponíveis
- **THEN** o gráfico SHALL exibir o regime e os limiares usados

#### Scenario: Dado defasado

- **WHEN** a maior data disponível é anterior ao último dia útil esperado
- **THEN** o gráfico SHALL exibir um aviso de defasagem

#### Scenario: Feriado não gera aviso

- **WHEN** a maior data disponível é o dia útil anterior a um feriado
- **THEN** o gráfico NÃO SHALL exibir aviso de defasagem

#### Scenario: Estado vazio

- **WHEN** não há dados
- **THEN** o gráfico SHALL exibir uma mensagem orientando a atualização

### Requirement: Atualização e estado da sub-aba

A sub-aba `Reservas Internacionais` SHALL carregar apenas o cache na primeira exibição e NÃO SHALL acessar a rede ao ser construída.

O `Atualizar` próprio SHALL buscar a série, gravar o cache bruto e disparar o pré-cálculo, preservando o estado ao alternar de sub-aba.

#### Scenario: Primeira exibição

- **WHEN** a sub-aba fica visível pela primeira vez
- **THEN** ela SHALL ler apenas o cache local
- **THEN** nenhuma requisição de rede SHALL ser iniciada

#### Scenario: Atualização

- **WHEN** o usuário clica em `Atualizar`
- **THEN** o sistema SHALL buscar a série de reservas
- **THEN** o pré-cálculo SHALL ser disparado após a atualização

#### Scenario: Estado preservado

- **WHEN** o usuário alterna para outra sub-aba e retorna
- **THEN** a janela e o estado anterior SHALL ser preservados

### Requirement: Exportação e payloads

O sistema SHALL expor a série e os indicadores em CSV e JSON, com proveniência e aviso de que o regime é um sinal direcional, não uma recomendação.

O CSV de série SHALL usar delimitador `;` e datas ISO; o JSON SHALL conter janela, série, indicadores, origem e `gerado_em`.

#### Scenario: CSV de série

- **WHEN** a exportação CSV é solicitada
- **THEN** a saída SHALL conter delimitador `;`, datas ISO e valor em US$ milhões

#### Scenario: JSON estruturado

- **WHEN** a exportação JSON é solicitada
- **THEN** a saída SHALL conter janela, série, indicadores, origem e `gerado_em`

#### Scenario: Sem dados

- **WHEN** não há dados para a janela
- **THEN** a exportação SHALL falhar com mensagem que oriente a atualização

#### Scenario: Aviso de sinal

- **WHEN** o regime é exportado
- **THEN** o payload SHALL informar que se trata de sinal direcional, não de recomendação

### Requirement: Ponteiro de espera ao atualizar

Enquanto o `Atualizar` da sub-aba Reservas Internacionais estiver em andamento, a janela SHALL exibir o ponteiro de espera `watch`. O ponteiro SHALL voltar ao padrão quando a atualização terminar, inclusive em caso de falha.

O ponteiro de espera NÃO SHALL substituir o estado da statusbar, o snapshot anterior nem o aviso de defasagem.

#### Scenario: Ponteiro durante a atualização

- **WHEN** o usuário aciona `Atualizar` na sub-aba Reservas Internacionais
- **THEN** a janela SHALL exibir o ponteiro `watch`
- **THEN** o ponteiro SHALL permanecer durante a busca da série, a persistência do cache, o pré-cálculo e o desenho do gráfico

#### Scenario: Ponteiro restaurado após sucesso

- **WHEN** a atualização termina com sucesso
- **THEN** a janela SHALL restaurar o ponteiro padrão

#### Scenario: Ponteiro restaurado após falha

- **WHEN** a atualização termina com falha
- **THEN** a janela SHALL restaurar o ponteiro padrão
- **THEN** o snapshot anterior SHALL permanecer exibido e a falha SHALL ser identificada na statusbar

### Requirement: Feedback de carregamento do gráfico

A sub-aba `Reservas Internacionais` SHALL exibir `Processando as informações. Aguarde…` atrás do painel e ocultar o painel ao exibir/re-exibir a sub-aba ou ao acionar `Atualizar`. O painel SHALL voltar somente após a carga e o desenho concluírem, inclusive em falha. A troca de janela SHALL manter o painel visível e usar apenas o ponteiro de espera.

#### Scenario: Seleção ou reexibição

- **WHEN** o usuário seleciona ou reexibe a sub-aba `Reservas Internacionais`
- **THEN** o painel SHALL ficar oculto antes da leitura do cache e do desenho
- **THEN** o texto fixo `Processando as informações. Aguarde…` SHALL ficar visível
- **THEN** o painel SHALL voltar após a carga e o desenho concluírem

#### Scenario: Atualizar

- **WHEN** o usuário aciona `Atualizar` na sub-aba `Reservas Internacionais`
- **THEN** o painel SHALL ficar oculto durante a busca, o processamento e o desenho
- **THEN** o painel SHALL voltar somente após o desenho e um repaint adicional

#### Scenario: Falha na carga ou no desenho

- **WHEN** a carga ou o desenho falha
- **THEN** o painel SHALL ser restaurado
- **THEN** a falha SHALL ser identificada na statusbar

#### Scenario: Troca de janela

- **WHEN** o usuário troca a janela de 12 meses ou 3 anos
- **THEN** o painel SHALL permanecer visível
- **THEN** apenas o ponteiro de espera SHALL indicar o redesenho

### Requirement:### Requirement: Persistência e consulta das reservas via repositório
O sistema SHALL persistir as observações diárias das reservas internacionais (BCB SGS 13621) no repositório local e consultá-las via repositório, preservando valor em US$ milhões, unidade, origem, método e horário de extração, com o cache bruto mantido para auditoria.

#### Scenario: Observações persistidas
- **WHEN** a série de reservas é atualizada
- **THEN** cada observação é persistida com data, valor em US$ milhões, fonte e `fetched_at`
- **THEN** o snapshot bruto permanece no cache

#### Scenario: Consulta local sem rede
- **WHEN** a sub-aba ou a exportação consulta a série local
- **THEN** os dados vêm do repositório
- **THEN** nenhuma requisição de rede é iniciada

#### Scenario: Histórico preservado
- **WHEN** a série é importada do cache bruto com histórico de três anos
- **THEN** todas as observações disponíveis são preservadas no repositório

#### Scenario: Ausência não vira zero
- **WHEN** uma data não possui observação na fonte
- **THEN** nenhuma observação é criada para aquela data
