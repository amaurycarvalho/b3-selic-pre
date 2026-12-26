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

#### Scenario: Backup cobre todos os domínios migrados
- **WHEN** o backup é gerado após todo o Tesouro, mercado, Focus, taxas SELIC Pré e feriados estarem persistidos
- **THEN** a restauração preserva os dados e metadados desses domínios
- **THEN** a versão de schema do backup é compatível com a aplicação

#### Scenario: Recuperação após expiração do cache bruto
- **WHEN** o cache bruto de um domínio já expirou e o banco precisa ser recuperado
- **THEN** a recuperação usa um backup válido do SQLite
- **THEN** o sistema informa explicitamente que a reconstrução pelos arquivos brutos não está disponível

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

### Requirement: Retenção por domínio e housekeeping de dados brutos migrados

O sistema SHALL distinguir dados persistentes normalizados no SQLite, artefatos
derivados reconstruíveis e arquivos brutos de aquisição. O histórico normalizado
SHALL permanecer sem exclusão automática, exceto por regra explícita do domínio
(como a janela de anos do calendário). Arquivos brutos já persistidos SHALL ser
mantidos por um TTL de graça após a persistência verificada: 30 dias por padrão
e 90 dias para M2 e snapshots mensais, configurável por domínio.

#### Scenario: Histórico normalizado permanece
- **WHEN** uma consulta usa uma janela recente
- **THEN** os registros antigos continuam armazenados no SQLite
- **THEN** a remoção do arquivo bruto não remove esses registros

#### Scenario: Bruto verificado expira após o TTL
- **WHEN** o arquivo bruto foi importado com sucesso, o hash e as linhas conferem e o TTL de graça passou
- **THEN** o arquivo bruto pode ser removido pelo housekeeping do domínio
- **THEN** o domínio continua respondendo pelo SQLite

#### Scenario: M2 e snapshots mensais têm TTL maior
- **WHEN** o arquivo bruto pertence ao domínio M2 ou a um snapshot mensal
- **THEN** o TTL de graça é de 90 dias
- **THEN** arquivos dentro dessa janela são preservados

#### Scenario: Importação não verificada preserva o bruto
- **WHEN** a persistência falhou, está pendente ou o hash/contagem diverge
- **THEN** o arquivo bruto correspondente não é removido

#### Scenario: Limpeza concorrente ou somente leitura não apaga
- **WHEN** uma limpeza ocorre com outro processo usando o domínio ou durante leitura somente cache
- **THEN** a limpeza respeita o lock do domínio
- **THEN** leituras somente cache não removem, renomeiam nem alteram arquivos

#### Scenario: Arquivo modificado ou desconhecido é ignorado
- **WHEN** um arquivo bruto foi modificado após a verificação, está corrompido ou não segue o padrão
- **THEN** ele é ignorado pela limpeza
- **THEN** as demais remoções não são interrompidas

#### Scenario: Repositório opera sem o bruto expirado
- **WHEN** o arquivo bruto não existe mais porque expirou
- **THEN** as leituras do domínio usam o SQLite como fonte
- **THEN** o repositório não é tratado como vazio nem esvaziado

#### Scenario: Política documentada
- **WHEN** a política de retenção é consultada na documentação
- **THEN** ela diferencia dados persistentes, derivados reconstruíveis, cache temporário e brutos com TTL de auditoria/recuperação

### Requirement: Índices orientados a consultas reais

O sistema SHALL criar índices apenas para consultas efetivamente usadas e cuja
medição demonstre benefício. Antes de criar índices, as consultas com filtros
opcionais SHALL usar variantes estáticas que permitam ao SQLite aproveitar
faixas de índice, sem predicados que anulem o range scan. Consultas de último
registro SHALL limitar o resultado no banco em vez de carregar o histórico
completo.

#### Scenario: Filtro de período usa faixa de índice
- **WHEN** uma consulta filtra por série/título e intervalo de datas
- **THEN** o plano do SQLite usa busca por faixa no índice aplicável
- **THEN** linhas fora do intervalo não são transferidas para a aplicação

#### Scenario: Último registro sem histórico completo
- **WHEN** o sistema lê a observação mais recente de uma série
- **THEN** a consulta retorna apenas o registro mais recente
- **THEN** o histórico completo da série não é carregado

#### Scenario: Índice somente após medição
- **WHEN** uma consulta quente é medida antes e depois de um índice candidato
- **THEN** o índice é adicionado em nova migração append-only somente se o ganho for comprovado e o custo de escrita aceitável
- **THEN** a decisão e a medição ficam documentadas

#### Scenario: Consulta sem consumidor real não ganha índice
- **WHEN** uma consulta por prazo existe apenas como contrato ou teste sem uso de produção
- **THEN** nenhum índice especulativo é criado para ela

### Requirement: Consultas de leitura eficientes

O sistema SHALL evitar trabalho repetido nas leituras: assinaturas do cache bruto
não SHALL percorrer todos os arquivos a cada leitura quando nada mudou e a
construção de payloads SHALL evitar roundtrips e conexões desnecessárias quando
a medição indicar custo relevante.

#### Scenario: Assinatura do cache reutilizada
- **WHEN** o cache bruto não muda entre duas leituras
- **THEN** o sistema não recalcula a assinatura percorrendo todos os arquivos em cada leitura
- **THEN** alterações reais no bruto continuam detectadas

#### Scenario: Leitura repository-first evita parse redundante
- **WHEN** o dado bruto já está persistido com o mesmo hash e o repositório contém os registros
- **THEN** a leitura usa o SQLite sem parsear novamente o CSV/JSON bruto
- **THEN** o resultado é equivalente ao caminho anterior

#### Scenario: Medição antes de otimizar
- **WHEN** uma otimização de consulta ou payload é proposta
- **THEN** existe medição antes e depois com dados representativos
- **THEN** a alteração não muda regras financeiras nem formatos observáveis

### Requirement: Auditoria de migração de caches legados

O sistema SHALL oferecer um relatório headless e somente leitura da migração
por domínio, com contagens de arquivos/registros importados, já presentes,
pendentes, legados, inválidos e verificados, além do motivo de cada preservação
ou falha. O relatório NÃO SHALL criar, alterar ou remover arquivos, tabelas ou
dados.

#### Scenario: Relatório explica a ausência de datas legadas

- **WHEN** a auditoria encontra um arquivo legado fora do SQLite
- **THEN** o relatório SHALL informar domínio, chave e motivo da não importação
- **THEN** a execução da auditoria NÃO SHALL modificar o banco nem o cache

#### Scenario: Relatório distingue dados normalizados de artefatos ignorados

- **WHEN** o banco contém os dados normalizados e existem artefatos derivados legados no cache
- **THEN** o relatório SHALL distinguir dados persistidos, brutos pendentes e artefatos legados ignorados
- **THEN** cada artefato legado SHALL ter um motivo de preservação ou elegibilidade de limpeza

#### Scenario: Falha de migração é diagnosticável

- **WHEN** uma importação falha por validação, conflito ou persistência
- **THEN** o relatório SHALL expor o motivo da falha e o arquivo preservado
- **THEN** a falha NÃO SHALL ser apresentada como ausência silenciosa de dados

### Requirement: Importação legada idempotente e não destrutiva

A migração de caches legados SHALL validar integralmente cada entrada antes da
transação, importar somente chaves ausentes no SQLite e NÃO SHALL sobrescrever
dados já persistidos. O arquivo bruto SHALL permanecer inalterado em sucesso,
conflito ou falha, e a verificação só SHALL ser registrada após confirmação de
que os registros persistidos correspondem à entrada validada.

#### Scenario: Importação repetida é idempotente

- **WHEN** a migração é executada novamente sem mudança no arquivo legado
- **THEN** nenhuma linha duplicada ou sobrescrita SHALL ser criada
- **THEN** o resultado SHALL indicar que a chave já estava persistida

#### Scenario: Conflito com dado existente preserva o SQLite

- **WHEN** o arquivo legado contém uma data já existente no SQLite com conteúdo diferente
- **THEN** os dados persistidos SHALL permanecer intactos
- **THEN** o conflito SHALL ser registrado no relatório
- **THEN** o arquivo legado NÃO SHALL ser apagado

#### Scenario: Falha de persistência preserva o bruto

- **WHEN** a transação de importação falha após a validação
- **THEN** o banco SHALL reverter a transação
- **THEN** o arquivo bruto SHALL permanecer inalterado
- **THEN** nenhuma verificação SHALL ser registrada

### Requirement: Backfill de verificação de dados já migrados

Quando o SQLite já contiver os dados normalizados e o arquivo bruto ainda
existir com hash compatível com os metadados persistidos, o sistema SHALL
registrar o carimbo de verificação sem reimportar nem modificar o bruto. O
backfill SHALL ser idempotente e NÃO SHALL criar carimbo quando o hash divergir
ou a presença normalizada não estiver confirmada.

#### Scenario: Dados já migrados recebem carimbo de verificação

- **WHEN** um domínio já está persistido com hash compatível e o arquivo bruto ainda existe
- **THEN** o sistema SHALL registrar a verificação com o hash atual do arquivo
- **THEN** os dados normalizados e o arquivo bruto NÃO SHALL ser alterados

#### Scenario: Hash divergente não é verificado

- **WHEN** o arquivo bruto foi modificado em relação aos metadados persistidos
- **THEN** nenhum carimbo SHALL ser gravado
- **THEN** o arquivo SHALL permanecer preservado para reimportação ou diagnóstico

#### Scenario: Backfill não renova carimbo existente

- **WHEN** já existe verificação com o mesmo hash
- **THEN** o instante de verificação original SHALL ser preservado

### Requirement: Housekeeping seguro de artefatos legados

O housekeeping de artefatos legados SHALL operar somente em caminhos
allowlisted, sob lock do domínio, e remover um artefato apenas quando houver
equivalente normalizado verificado no SQLite e o prazo de graça tiver vencido.
Arquivos desconhecidos, symlinks, entradas modificadas, corrompidas ou sem
verificação SHALL ser preservados e reportados; uma execução de simulação NÃO
SHALL remover nada.

#### Scenario: Simulação não modifica o cache

- **WHEN** o housekeeping legado é executado em modo de relatório/simulação
- **THEN** nenhum arquivo SHALL ser removido ou alterado
- **THEN** o relatório SHALL listar o que seria removido e o motivo

#### Scenario: Artefato derivado legado é removido com segurança

- **WHEN** o artefato legado está na allowlist, o equivalente normalizado está verificado e o prazo de graça venceu
- **THEN** o artefato SHALL ser removido sob o lock do domínio
- **THEN** os dados normalizados no SQLite SHALL permanecer intactos

#### Scenario: Arquivo não verificado ou desconhecido é preservado

- **WHEN** um arquivo legado não tem equivalente verificado, tem nome fora da allowlist, é symlink ou foi modificado
- **THEN** ele SHALL permanecer no disco
- **THEN** o motivo SHALL ser registrado sem interromper a limpeza dos demais
