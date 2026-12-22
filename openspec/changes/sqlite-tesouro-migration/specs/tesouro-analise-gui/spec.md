# Spec Delta

## MODIFIED Requirements

### Requirement: Carregamento lazy e cache
Na primeira exibição de uma sub-aba, o sistema SHALL consultar apenas o
repositório SQLite do Tesouro, sem parse de CSV e sem rede. Se os dados faltarem
mas houver cache bruto válido, ele SHALL importar o cache bruto uma vez em
background, persistir no repositório e desenhar, sem download. Sem dados no
repositório nem cache bruto, a sub-aba SHALL orientar “clique em Atualizar”.
Cada sub-aba SHALL ter “Atualizar” e “Ignorar cache”.

#### Scenario: Cache na primeira exibição
- **WHEN** a sub-aba fica visível pela primeira vez e há dados válidos no repositório
- **THEN** os gráficos SHALL ser desenhados a partir das consultas ao repositório
- **THEN** nenhum CSV bruto SHALL ser lido ou parseado
- **THEN** nenhuma requisição SHALL ser feita

#### Scenario: Séries ausentes com cache bruto
- **WHEN** o repositório não tem dados da sub-aba mas há cache bruto válido
- **THEN** o cache bruto SHALL ser importado uma vez em background
- **THEN** o resultado SHALL ser persistido no repositório
- **THEN** nenhum download SHALL ser iniciado

#### Scenario: Sem cache
- **WHEN** a sub-aba fica visível e não há dados no repositório nem cache bruto válido
- **THEN** ela SHALL orientar o clique em “Atualizar”
- **THEN** nenhum download SHALL ser iniciado

#### Scenario: Ignorar cache
- **WHEN** o usuário marca “Ignorar cache” e clica em “Atualizar”
- **THEN** o sistema SHALL fazer uma verificação condicional
- **THEN** uma resposta `304` SHALL reutilizar o cache bruto

### Requirement: Troca de janela com séries pré-calculadas
Uma troca de janela SHALL obter os dados por filtragem e agregação das consultas
ao repositório SQLite, sem ler ou parsear o CSV bruto e sem acessar a rede. Os
valores SHALL continuar ancorados na maior data disponível da fonte.

#### Scenario: Troca de janela
- **WHEN** o usuário alterna entre 14d, 3m, 12m e 3a
- **THEN** a sub-aba SHALL reutilizar as consultas ao repositório
- **THEN** nenhum CSV bruto SHALL ser lido ou parseado
- **THEN** nenhuma requisição de rede SHALL ser feita

#### Scenario: Sem projeção
- **WHEN** uma janela é aplicada
- **THEN** o gráfico SHALL conter apenas períodos observados
- **THEN** nenhum período futuro SHALL ser desenhado

### Requirement: Pré-cálculo automático após atualização
Após uma atualização bem-sucedida de uma sub-aba, o sistema SHALL importar, fora
da thread da UI, as fontes cujo conteúdo bruto mudou para o repositório,
reutilizando os dados já parseados pelo refresh. A preparação NÃO SHALL bloquear
a exibição dos gráficos atualizados. Um `304` ou conteúdo idêntico NÃO SHALL
disparar reimportação.

#### Scenario: Atualizar com mudança
- **WHEN** o refresh muda o conteúdo bruto de uma fonte
- **THEN** a importação dessa fonte para o repositório SHALL iniciar automaticamente
- **THEN** os gráficos atualizados SHALL ser desenhados a partir dos dados do refresh
- **THEN** a UI NÃO SHALL ficar bloqueada durante a importação

#### Scenario: Atualizar sem mudança
- **WHEN** o refresh recebe `304` ou o conteúdo bruto permanece idêntico
- **THEN** nenhuma reimportação SHALL ser iniciada

#### Scenario: Falha no pré-cálculo
- **WHEN** a importação ou a consulta ao repositório falha
- **THEN** o refresh SHALL permanecer bem-sucedido
- **THEN** os gráficos SHALL ser desenhados a partir dos dados atualizados
- **THEN** a série válida anterior SHALL continuar utilizável

### Requirement: Sobreposição do estoque BTD na sub-aba Estoque
A sub-aba `Estoque` SHALL usar a sobreposição do BTD persistida no repositório
quando ela acrescentar meses ausentes no CKAN, tanto na leitura quanto na
atualização, sem alterar as demais sub-abas. A data-base e o status SHALL
refletir o mês mais recente entre CKAN e BTD.

#### Scenario: Primeira exibição com sobreposição em cache
- **WHEN** a sub-aba `Estoque` fica visível e existem registros de CKAN e BTD no repositório
- **THEN** a sub-aba SHALL consultar o repositório sem acessar a rede
- **THEN** os gráficos SHALL incluir os meses do BTD ausentes no CKAN
- **THEN** o status SHALL indicar a data-base mais recente

#### Scenario: Atualização com BTD mais recente
- **WHEN** o usuário clica em `Atualizar` na sub-aba `Estoque`
- **THEN** o sistema SHALL atualizar o CKAN e a sobreposição BTD
- **THEN** os gráficos SHALL ser atualizados com os meses mais recentes disponíveis
- **THEN** a statusbar SHALL indicar quando a sobreposição BTD contribuiu com um mês mais recente

#### Scenario: BTD sem novidade
- **WHEN** a atualização do BTD não acrescenta meses ausentes no CKAN
- **THEN** os gráficos e a data-base SHALL permanecer os do CKAN
- **THEN** o status NÃO SHALL sugerir que o BTD forneceu dados novos

#### Scenario: Falha do BTD na atualização
- **WHEN** a atualização do BTD falha
- **THEN** a atualização do CKAN SHALL permanecer bem-sucedida
- **THEN** a statusbar SHALL informar a falha não bloqueante da complementação
- **THEN** a sub-aba SHALL continuar utilizável com os dados do CKAN e o BTD anterior persistido

#### Scenario: Demais sub-abas inalteradas
- **WHEN** a sobreposição BTD é usada em `Estoque`
- **THEN** `Apetite do mercado` NÃO SHALL ser alterada
- **THEN** `Visão geral` SHALL usar a série de estoque resultante sem exigir nova requisição ao BTD
