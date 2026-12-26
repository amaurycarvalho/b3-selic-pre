# Spec Delta

## ADDED Requirements

### Requirement: Carga cache-first de data passada na aba SELIC Pré

Ao atualizar a aba `SELIC Pré` para uma data passada, o sistema SHALL exibir a
curva do cache local sem acessar a rede quando existir cache válido, mesmo que a
data tenha mais de 30 dias. Sem cache, SHALL tentar o download apenas dentro da
janela de 30 dias; fora dela, SHALL manter o aviso de data muito antiga sem
tentar download.

#### Scenario: Data passada com cache é exibida sem rede

- **WHEN** o usuário atualiza a aba para uma data anterior a hoje que possui cache válido, inclusive com mais de 30 dias
- **THEN** a curva do cache SHALL ser exibida no gráfico
- **THEN** nenhuma requisição de rede SHALL ser iniciada
- **THEN** a indicação de origem SHALL identificar o cache e a data

#### Scenario: Data passada sem cache dentro de 30 dias tenta download

- **WHEN** o usuário atualiza a aba para uma data passada dentro de 30 dias sem cache
- **THEN** o sistema SHALL tentar baixar os dados da B3

#### Scenario: Data passada sem cache fora de 30 dias não baixa

- **WHEN** o usuário atualiza a aba para uma data passada com mais de 30 dias sem cache
- **THEN** o sistema SHALL exibir o aviso de data muito antiga
- **THEN** nenhuma requisição de rede SHALL ser iniciada
- **THEN** o limite de 30 dias SHALL aplicar-se apenas à decisão de download

#### Scenario: Atualização manual não força a rede com cache disponível

- **WHEN** o usuário aciona Buscar, F5 ou Enter para uma data passada com cache ou para hoje dentro do TTL
- **THEN** o cache SHALL ser exibido sem acesso à rede

### Requirement: Cache da data corrente limitado ao TTL

Ao atualizar a aba `SELIC Pré` para a data corrente, o sistema SHALL usar o cache
local somente quando a entrada estiver dentro do TTL. Fora do TTL ou sem cache,
SHALL tentar o download da data corrente.

#### Scenario: Hoje com cache dentro do TTL

- **WHEN** o usuário atualiza a aba para hoje e existe cache dentro do TTL
- **THEN** a curva do cache SHALL ser exibida
- **THEN** nenhuma requisição de rede SHALL ser iniciada

#### Scenario: Hoje com cache expirado tenta download

- **WHEN** o usuário atualiza a aba para hoje e o cache existente está fora do TTL
- **THEN** o sistema SHALL tentar baixar os dados atualizados da B3

#### Scenario: Hoje sem cache tenta download

- **WHEN** o usuário atualiza a aba para hoje e não existe cache para hoje
- **THEN** o sistema SHALL tentar baixar os dados da B3

### Requirement: Fallback de cache expirado de hoje em falha de conexão

Para a data corrente, quando houver falha de conexão e existir cache válido de
hoje, mesmo expirado, o sistema SHALL exibir essa curva no gráfico e mostrar a
mensagem de erro de conexão junto com o aviso de exibição do cache existente,
identificando a data e o horário do cache e a possibilidade de defasagem. A data
selecionada SHALL permanecer hoje e o cache NÃO SHALL ser alterado ou removido.

#### Scenario: Falha de conexão exibe cache expirado no gráfico

- **WHEN** o usuário atualiza a aba para hoje, o cache está expirado e o download falha por conexão
- **THEN** a curva do cache expirado SHALL ser exibida no gráfico
- **THEN** a barra de status SHALL mostrar o erro de conexão e o aviso de exibição do cache existente
- **THEN** a mensagem SHALL identificar a data e o horário do cache e indicar possível defasagem

#### Scenario: Cache expirado permanece intacto

- **WHEN** o cache expirado de hoje é exibido como fallback
- **THEN** o arquivo de cache SHALL permanecer inalterado no disco
- **THEN** a data de referência selecionada SHALL permanecer a data de hoje

#### Scenario: Evolução não sobrescreve o aviso de fallback

- **WHEN** a evolução está ativa e o fallback de cache expirado de hoje é exibido por falha de conexão
- **THEN** a busca histórica automática NÃO SHALL sobrescrever a mensagem de erro de conexão e aviso de cache

### Requirement: Sugestão de data em cache anterior em falha de conexão

Em falha de conexão sem cache exibível para a data de referência, o sistema SHALL
sugerir a maior data válida em cache estritamente anterior à data de referência,
sem alterar a data selecionada nem exibir o gráfico da alternativa. Sem data
anterior em cache, SHALL exibir apenas a mensagem de erro de falha de conexão.

#### Scenario: Data passada sem cache sugere data anterior

- **WHEN** a data de referência é passada, não há cache para ela e o download falha por conexão, mas existe data anterior em cache
- **THEN** a mensagem de erro de conexão SHALL sugerir a maior data em cache estritamente anterior à data de referência
- **THEN** a data selecionada NÃO SHALL ser alterada
- **THEN** o gráfico da data sugerida NÃO SHALL ser exibido

#### Scenario: Hoje sem cache sugere a data mais recente em cache

- **WHEN** a data de referência é hoje, não há cache para hoje e o download falha por conexão, mas existe data anterior em cache
- **THEN** a mensagem de erro de conexão SHALL sugerir a data mais recente em cache anterior a hoje

#### Scenario: Sem data anterior em cache

- **WHEN** o download falha por conexão e não existe data válida em cache anterior à data de referência
- **THEN** a barra de status SHALL exibir apenas a mensagem de erro de falha de conexão

#### Scenario: Aviso de data antiga sem cache inclui sugestão

- **WHEN** a data de referência é passada, tem mais de 30 dias, não tem cache e existe data anterior em cache
- **THEN** o aviso de data muito antiga SHALL incluir a sugestão da maior data em cache estritamente anterior
- **THEN** nenhuma requisição de rede SHALL ser iniciada

### Requirement: Fallbacks restritos a falha de conexão

Os fallbacks de cache e as sugestões de data SHALL ser acionados somente em falha
de conexão. Erros de dados ou de persistência SHALL manter o tratamento atual,
sem exibir cache expirado como fallback de conexão nem sugerir data alternativa.

#### Scenario: Erro de dados mantém tratamento atual

- **WHEN** a atualização falha por dados inválidos mesmo havendo cache disponível
- **THEN** o erro de dados SHALL ser exibido sem fallback de cache nem sugestão de data

#### Scenario: Erro de persistência mantém tratamento atual

- **WHEN** a atualização falha por persistência local
- **THEN** o tratamento de erro de persistência SHALL permanecer distinto da falha de conexão
- **THEN** nenhuma sugestão de data por falha de conexão SHALL ser exibida
