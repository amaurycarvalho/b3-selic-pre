# local-database Specification

## Purpose

Fornecer uma fundação de persistência local em SQLite autogerenciada, com
conexão centralizada, migrações versionadas, backup e recuperação, representação
decimal exata e configuração defensiva, preservando os caches brutos das fontes.

## Requirements

### Requirement: Banco local em diretório de dados XDG
O sistema SHALL criar automaticamente o banco em
`$XDG_DATA_HOME/b3-selic-pre/database/b3-selic-pre.db`, com fallback por
plataforma, na primeira operação que precisar de persistência, mantendo os
caches brutos em `$XDG_CACHE_HOME/b3-selic-pre/`.

#### Scenario: Banco criado automaticamente
- **WHEN** a primeira operação que requer persistência é executada e o banco não existe
- **THEN** o banco é criado e inicializado no diretório de dados da aplicação

#### Scenario: Banco existente é reaberto
- **WHEN** a aplicação inicia com um banco já existente e válido
- **THEN** o banco é reaberto sem perda de dados e sem recriação

#### Scenario: Caminho de dados por plataforma
- **WHEN** `XDG_DATA_HOME` está definido no Linux
- **THEN** o banco é armazenado sob esse diretório; quando não está definido, o diretório padrão da plataforma é usado

#### Scenario: Cache bruto permanece separado
- **WHEN** o banco é criado ou atualizado
- **THEN** os arquivos brutos permanecem no diretório de cache, fora do banco

### Requirement: Configuração centralizada e idêntica de conexões
Toda conexão SHALL ser obtida por configuração centralizada com
`foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout` inicial de 5000 ms e
transações explícitas; nenhum módulo externo SHALL configurar PRAGMAs ou
controlar o ciclo de vida de conexões diretamente.

#### Scenario: Nova conexão é configurada
- **WHEN** uma conexão é aberta pela infraestrutura de persistência
- **THEN** as opções obrigatórias são aplicadas antes de qualquer operação

#### Scenario: Conexões auxiliares recebem a mesma configuração
- **WHEN** uma conexão é criada para backup, verificação de integridade, migração ou teste
- **THEN** ela passa pela mesma configuração centralizada

#### Scenario: Timeout de bloqueio configurado
- **WHEN** uma operação encontra o banco bloqueado por outro escritor
- **THEN** ela aguarda até o `busy_timeout` e, se exceder, falha com erro operacional explícito

### Requirement: Transações explícitas e concorrência segura
Operações de escrita SHALL ocorrer em transações curtas e serializadas, leituras
SHALL suportar concorrência, e nenhuma transação SHALL permanecer aberta durante
download ou processamento externo.

#### Scenario: Rollback em falha
- **WHEN** uma escrita falha no meio de uma transação
- **THEN** todas as alterações daquela transação são revertidas

#### Scenario: Leituras concorrentes
- **WHEN** múltiplas leituras ocorrem enquanto há um escritor ativo em WAL
- **THEN** as leituras retornam dados consistentes sem falhar por bloqueio

#### Scenario: Escritas concorrentes serializam
- **WHEN** dois processos tentam escrever simultaneamente
- **THEN** as escritas são serializadas sem corromper o banco

#### Scenario: Transação não cobre trabalho externo
- **WHEN** um download ou processamento externo está em andamento
- **THEN** nenhuma transação de banco permanece aberta durante essa atividade

### Requirement: Migrações versionadas
O schema SHALL ser versionado por `PRAGMA user_version`; somente migrações
pendentes SHALL ser executadas, de forma transacional, e uma falha SHALL deixar
a versão anterior intacta; migrações destrutivas SHALL NOT rodar automaticamente.

#### Scenario: Migrações sequenciais
- **WHEN** o banco está em uma versão anterior e existem migrações pendentes
- **THEN** apenas as migrações pendentes são aplicadas em ordem e a versão é atualizada

#### Scenario: Migração inválida é rejeitada
- **WHEN** uma migração falha durante a execução
- **THEN** a transação é revertida e a versão anterior do banco é preservada

#### Scenario: Migração destrutiva não é automática
- **WHEN** uma migração destrutiva está registrada
- **THEN** ela não é executada automaticamente na abertura do banco

### Requirement: Verificação de integridade, backup e recuperação
O sistema SHALL verificar integridade com `PRAGMA integrity_check`, gerar backups
pela API de backup do SQLite (não por cópia simples do arquivo ativo) e, diante
de banco corrompido ou incompatível, apresentar erro explícito com recuperação
por backup ou arquivos brutos, sem descartar o banco silenciosamente.

#### Scenario: Corrupção é detectada
- **WHEN** a verificação de integridade encontra um banco corrompido
- **THEN** o sistema reporta o problema explicitamente e não descarta o arquivo

#### Scenario: Backup consistente com WAL ativo
- **WHEN** um backup é gerado com o banco em uso e em modo WAL
- **THEN** o backup representa um estado consistente do banco

#### Scenario: Restauração a partir de backup
- **WHEN** o banco é restaurado a partir de um backup válido
- **THEN** os dados e o schema correspondem ao estado do backup

### Requirement: Representação decimal exata e centralizada
Valores decimais SHALL ser convertidos por uma camada central, usando `INTEGER`
escalado por padrão, `TEXT` canônico para precisão variável, `REAL` apenas para
derivados explicitamente aproximados e híbrido somente quando a representação
original for requerida; conversões SHALL NOT usar `float`, SHALL validar escala e
limite e SHALL NOT arredondar silenciosamente.

#### Scenario: Round-trip de INTEGER escalado
- **WHEN** um `Decimal` é convertido para `INTEGER` escalado e recuperado
- **THEN** o valor recuperado é exatamente igual ao original

#### Scenario: Round-trip de TEXT canônico
- **WHEN** um `Decimal` é convertido para `TEXT` canônico e recuperado
- **THEN** o valor recuperado é exatamente igual ao original

#### Scenario: Precisão superior à escala é rejeitada
- **WHEN** um valor tem mais casas decimais do que a escala definida para o campo
- **THEN** a conversão é rejeitada sem arredondamento

#### Scenario: Overflow é rejeitado
- **WHEN** o valor escalado excede os limites do inteiro de 64 bits
- **THEN** a conversão é rejeitada com erro explícito

#### Scenario: Valor nulo é preservado
- **WHEN** um campo decimal opcional é nulo
- **THEN** o nulo é preservado na persistência e recuperação

#### Scenario: Ordenação numérica no SQL
- **WHEN** valores escalados são comparados ou ordenados em consulta SQL
- **THEN** a ordem é numérica e correta

#### Scenario: Conversão financeira não usa float
- **WHEN** um valor financeiro é convertido para ou de persistência
- **THEN** nenhuma etapa intermediária utiliza ponto flutuante

### Requirement: Superfície de ataque do SQLite reduzida
Toda conexão SHALL desabilitar o carregamento de extensões, aplicar as opções
defensivas suportadas (`DEFENSIVE`, `TRUSTED_SCHEMA` e `trusted_schema=OFF`) e os
limites de execução documentados; opções indisponíveis SHALL ser registradas sem
bloquear a execução.

#### Scenario: Carregamento de extensões desabilitado
- **WHEN** uma conexão é configurada
- **THEN** o carregamento dinâmico de extensões está desabilitado e não há API que o habilite

#### Scenario: Opções defensivas aplicadas
- **WHEN** uma conexão é configurada em um SQLite que suporta as opções
- **THEN** as opções defensivas são ativadas e registradas como aplicadas

#### Scenario: Opção indisponível é registrada
- **WHEN** a versão efetiva do SQLite não suporta uma opção defensiva
- **THEN** a condição é registrada no diagnóstico sem impedir a execução

#### Scenario: Limites de execução aplicados
- **WHEN** uma conexão é configurada
- **THEN** os limites de SQL, tamanho, colunas, profundidade de expressão, consultas compostas, bancos anexados e profundidade de triggers são aplicados

### Requirement: Consultas parametrizadas e identificadores permitidos
O acesso ao banco SHALL usar consultas parametrizadas para valores variáveis,
identificadores dinâmicos somente de allowlist explícita, e SHALL NOT expor SQL
arbitrário por GUI, CLI, MCP ou configuração.

#### Scenario: Valor externo não altera o SQL
- **WHEN** um valor proveniente de fonte externa é usado em consulta
- **THEN** ele é vinculado como parâmetro e não altera a estrutura do comando

#### Scenario: Identificador não permitido é rejeitado
- **WHEN** um nome dinâmico de tabela, coluna ou ordenação não pertence à allowlist
- **THEN** a operação é rejeitada

#### Scenario: SQL arbitrário não é exposto
- **WHEN** a aplicação é acessada pela GUI, CLI, MCP ou arquivos de configuração
- **THEN** não existe entrada que permita executar SQL arbitrário

### Requirement: Validação de entradas externas antes da persistência
Dados de fontes externas SHALL ser validados em estrutura, tipo, tamanho,
obrigatoriedade, datas e números antes de persistir; estruturas malformadas SHALL
ser rejeitadas; arquivos brutos SHALL permanecer fora do banco; arquivos SQLite
de terceiros SHALL NOT ser abertos na conexão principal.

#### Scenario: Entrada malformada é rejeitada
- **WHEN** uma fonte entrega valor não finito, tipo inválido ou precisão fora do permitido
- **THEN** a importação rejeita a entrada antes de gravar no banco

#### Scenario: Payload acima do limite é rejeitado
- **WHEN** uma resposta ou campo excede o tamanho máximo validado
- **THEN** a entrada é rejeitada antes da persistência

#### Scenario: Arquivos brutos fora do banco
- **WHEN** dados externos são importados
- **THEN** os arquivos brutos originais não são armazenados dentro do banco

#### Scenario: Arquivo SQLite de terceiro não é aberto
- **WHEN** um arquivo SQLite não pertence ao banco local da aplicação
- **THEN** ele não é aberto na conexão principal

### Requirement: Falha de persistência separada da falha de fonte
Falha de leitura ou escrita no banco local SHALL NOT ser reportada como falha de
comunicação com fonte externa, SHALL NOT apagar arquivo bruto válido e SHALL NOT
rebaixar o status da aquisição.

#### Scenario: Falha no banco após fonte bem-sucedida
- **WHEN** a fonte externa responde e valida, mas a gravação no banco falha
- **THEN** o erro é reportado como falha de persistência e o arquivo bruto válido é preservado

#### Scenario: Falha na fonte não corrompe o banco
- **WHEN** a aquisição externa falha
- **THEN** os dados previamente persistidos permanecem intactos

### Requirement: Diagnóstico de configuração SQLite
O sistema SHALL oferecer diagnóstico headless com a versão efetiva do SQLite e do
Python, disponibilidade e aplicação das opções defensivas, limites efetivos e
estado do carregamento de extensões, acessível em execução Python e empacotada,
sem bloquear a execução por versão.

#### Scenario: Diagnóstico reporta os campos obrigatórios
- **WHEN** o diagnóstico é solicitado
- **THEN** ele reporta versão do SQLite, versão do Python, opções defensivas, limites e estado de extensões

#### Scenario: Opções aplicadas e indisponíveis são distinguidas
- **WHEN** uma opção defensiva não está disponível na versão efetiva
- **THEN** o diagnóstico a identifica como indisponível

#### Scenario: Diagnóstico não bloqueia execução
- **WHEN** a versão do SQLite difere da esperada
- **THEN** o diagnóstico é produzido e a aplicação não é bloqueada por isso

### Requirement: Serviços dependem de contratos de repositório
Serviços de aplicação SHALL acessar dados persistidos por meio de contratos de
repositório e SHALL NOT depender de conexão SQLite ou de comandos SQL;
implementações de repositório pertencem à infraestrutura de persistência.

#### Scenario: Aplicação acessa dados via contrato
- **WHEN** um serviço de aplicação lê ou grava dados persistidos
- **THEN** ele usa um contrato de repositório injetado

#### Scenario: Nenhum SQL na aplicação ou domínio
- **WHEN** o código de `application` ou `domain` é inspecionado
- **THEN** ele não contém importação de SQLite nem comandos SQL
