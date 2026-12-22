# Spec Delta

## MODIFIED Requirements

### Requirement: Sub-aba Apetite do mercado

A sub-aba `Apetite do mercado` SHALL exibir o percentual de vendas da janela selecionada por família e por título, e a evolução da composição da demanda.

A base SHALL ser o valor de vendas. A janela padrão SHALL ser 14 dias. O percentual atual SHALL ser a agregação da janela, com rótulo explícito. A âncora de datas SHALL ser a maior data disponível de vendas/demanda da sub-aba, independentemente de o estoque estar defasado.

#### Scenario: Percentual atual agregado

- **WHEN** a sub-aba `Apetite do mercado` é exibida
- **THEN** o gráfico atual SHALL mostrar a agregação da janela selecionada
- **THEN** o rótulo SHALL indicar a janela

#### Scenario: Evolução da demanda

- **WHEN** a janela é 14 dias
- **THEN** a evolução SHALL usar buckets diários
- **WHEN** a janela é 3 meses
- **THEN** a evolução SHALL usar buckets semanais
- **WHEN** a janela é 12 meses ou 3 anos
- **THEN** a evolução SHALL usar buckets mensais

#### Scenario: Fluxo líquido

- **WHEN** o detalhe da sub-aba é exibido
- **THEN** o fluxo líquido (vendas − recompras) SHALL estar disponível
- **THEN** vencimentos e cupons NÃO SHALL compor o fluxo

#### Scenario: Âncora independente do estoque

- **WHEN** `Apetite do mercado` é carregada pelo repositório e a maior data de vendas é posterior ao último mês de estoque
- **THEN** a data-base, a statusbar e os períodos dos gráficos SHALL usar a maior data de vendas
- **THEN** a janela e os dados SHALL incluir as vendas até essa data, sem truncar no mês de estoque

#### Scenario: Demais sub-abas preservam a âncora

- **WHEN** `Estoque` é carregada
- **THEN** a data-base SHALL ser o último mês de estoque disponível
- **WHEN** `Visão geral` é carregada
- **THEN** a data-base SHALL permanecer ancorada no último mês de estoque para comparar estoque e apetite na mesma referência

### Requirement: Leitura inicial sem bloquear a UI

A primeira exibição de uma sub-aba SHALL ler apenas o cache, em thread separada
da UI, e atualizar os widgets via `root.after`.

A verificação de disponibilidade SHALL usar metadados leves do repositório, sem
ler linhas nem construir snapshots na thread da UI. A leitura SHALL ser restrita
aos dados da sub-aba: `Visão geral` lê estoque e vendas; `Estoque` lê apenas
estoque; `Apetite do mercado` lê vendas e recompras.

#### Scenario: Sub-aba visível é a única construída

- **WHEN** o usuário seleciona `Tesouro Direto`
- **THEN** apenas a sub-aba visível SHALL ser construída
- **THEN** as demais SHALL permanecer sem conteúdo até a primeira visibilidade

#### Scenario: Cache não bloqueia

- **WHEN** a sub-aba visível é construída
- **THEN** a verificação de disponibilidade SHALL consultar apenas metadados
- **THEN** a leitura dos dados SHALL ocorrer fora da thread da UI
- **THEN** nenhuma requisição de rede SHALL ser iniciada

#### Scenario: Carregamento restrito à sub-aba

- **WHEN** a sub-aba visível inicia a leitura do repositório
- **THEN** somente as origens necessárias à sub-aba SHALL ser consultadas
- **THEN** a UI SHALL permanecer responsiva durante a carga
