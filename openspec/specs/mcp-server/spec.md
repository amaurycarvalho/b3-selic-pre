# MCP Server

## Purpose

Expor os dados da aplicação a clientes MCP por um servidor `stdio` somente leitura, com protocolo moderno, preparação opcional na inicialização e ciclo de vida controlado pelo cliente.

## Requirements

### Requirement: Subcomando MCP e transporte stdio

O sistema SHALL oferecer o subcomando `b3-selic-pre mcp`, que inicia um servidor MCP via `stdio`. O cliente lança o processo e troca mensagens JSON-RPC delimitadas por newline em `stdin` e `stdout`. O servidor SHALL encerrar ao receber EOF em `stdin`.

O servidor NÃO SHALL escrever em `stdout` nada que não seja uma mensagem JSON-RPC válida. Logs e diagnósticos SHALL ser escritos em `stderr`.

#### Scenario: Servidor inicia e responde

- **WHEN** o cliente executa `b3-selic-pre mcp` e envia uma requisição JSON-RPC em `stdin`
- **THEN** o servidor SHALL responder em `stdout` com uma única linha JSON-RPC
- **THEN** nenhuma outra saída SHALL ser escrita em `stdout`

#### Scenario: EOF encerra o servidor

- **WHEN** o cliente fecha `stdin`
- **THEN** o servidor SHALL encerrar prontamente com código de saída `0`

#### Scenario: Diagnóstico vai para stderr

- **WHEN** o servidor precisa registrar progresso, aviso ou erro interno
- **THEN** a mensagem SHALL ser escrita em `stderr`
- **THEN** `stdout` SHALL permanecer exclusivo para mensagens JSON-RPC

### Requirement: Preparação opcional na inicialização

O subcomando `mcp` SHALL aceitar `--atualizar` e `--data <AAAA-MM-DD>`. Com `--atualizar`, SHALL executar antes do servidor a carga de `atualizar` com a data padrão; com `--data`, com a data informada; com ambos, uma carga com a data informada. A preparação SHALL reutilizar a carga, rodar sob o lock compartilhado, registrar progresso em `stderr`, sem escrever em `stdout` e liberar o lock antes de atender. Falha SHALL abortar a inicialização; sem preparação, o servidor SHALL usar o cache local.

#### Scenario: Atualização padrão antes do servidor

- **WHEN** o usuário executa `b3-selic-pre mcp --atualizar`
- **THEN** o sistema SHALL carregar os dados da data de referência padrão antes de atender
- **THEN** o lock de ação SHALL ser liberado antes do início do atendimento

#### Scenario: Data explícita antes do servidor

- **WHEN** o usuário executa `b3-selic-pre mcp --data 2026-06-10`
- **THEN** o sistema SHALL carregar os dados de 2026-06-10 antes de atender

#### Scenario: Ambos os parâmetros fazem uma única carga

- **WHEN** o usuário executa `b3-selic-pre mcp --atualizar --data 2026-06-10`
- **THEN** o sistema SHALL executar uma única carga usando 2026-06-10
- **THEN** o sistema NÃO SHALL executar uma segunda carga para a data padrão

#### Scenario: Falha na preparação não inicia o servidor

- **WHEN** a carga de preparação falha
- **THEN** o sistema SHALL registrar o erro em `stderr`
- **THEN** o sistema SHALL encerrar com código diferente de zero
- **THEN** o servidor NÃO SHALL iniciar o atendimento

#### Scenario: Sem preparação lê o cache

- **WHEN** o usuário executa `b3-selic-pre mcp` sem `--atualizar` e sem `--data`
- **THEN** o sistema NÃO SHALL acessar a B3 ou a CVM
- **THEN** o servidor SHALL iniciar lendo o cache local padrão

#### Scenario: Preparação não é uma tool

- **WHEN** um cliente lista as tools disponíveis
- **THEN** a preparação NÃO SHALL aparecer como tool
- **THEN** nenhuma chamada JSON-RPC SHALL executar atualização de dados

### Requirement: Protocolo moderno 2026-07-28

O servidor SHALL implementar MCP `2026-07-28`, com versão e capacidades declaradas em `_meta` por requisição, sem handshake `initialize` no modo moderno. Requisições sem `protocolVersion` ou `clientCapabilities` SHALL ser rejeitadas com `-32602`. O servidor SHALL implementar `server/discover`, retornando versões suportadas, capacidades e identidade. Versão não suportada SHALL responder `-32022` com as versões suportadas. Todo resultado moderno SHALL incluir `resultType=complete`.

#### Scenario: Descoberta retorna versão e identidade

- **WHEN** o cliente envia `server/discover` com `_meta` válido
- **THEN** a resposta SHALL conter `supportedVersions`, `capabilities` e `io.modelcontextprotocol/serverInfo`
- **THEN** `supportedVersions` SHALL conter `2026-07-28`

#### Scenario: Versão não suportada

- **WHEN** o cliente envia uma requisição com versão de protocolo não suportada
- **THEN** o servidor SHALL responder com código `-32022`
- **THEN** os dados do erro SHALL listar as versões suportadas e a versão solicitada

#### Scenario: Metadados obrigatórios ausentes

- **WHEN** uma requisição não contém `_meta` ou não contém a versão/capacidades obrigatórias
- **THEN** o servidor SHALL responder com código `-32602`

#### Scenario: Initialize legado é rejeitado

- **WHEN** o cliente já enviou uma requisição moderna com `_meta` na mesma conexão e depois envia `initialize`
- **THEN** o servidor SHALL responder com código `-32601`
- **THEN** a mensagem SHALL nomear a versão de protocolo suportada `2026-07-28`
- **THEN** o servidor NÃO SHALL iniciar um handshake legado nessa conexão

#### Scenario: Resultado completo

- **WHEN** uma requisição moderna é atendida com sucesso
- **THEN** o resultado SHALL conter `resultType` igual a `complete`

### Requirement: Listagem e chamada de tools

O servidor SHALL responder a `tools/list` com o catálogo de tools disponíveis, em ordem determinística. Quando houver continuação, a resposta SHALL incluir `nextCursor`.

O servidor SHALL responder a `tools/call` executando a tool solicitada e devolvendo o resultado em JSON estruturado. Uma tool desconhecida SHALL ser rejeitada com `-32602`.

#### Scenario: Listagem de tools

- **WHEN** o cliente envia `tools/list`
- **THEN** o servidor SHALL devolver as tools disponíveis com nome, descrição e schema de entrada
- **THEN** a ordem SHALL ser a mesma em chamadas sucessivas enquanto o catálogo não mudar

#### Scenario: Chamada de tool conhecida

- **WHEN** o cliente envia `tools/call` com uma tool e argumentos válidos
- **THEN** o servidor SHALL devolver o resultado estruturado da tool
- **THEN** o resultado SHALL conter `resultType` igual a `complete`

#### Scenario: Tool desconhecida

- **WHEN** o cliente envia `tools/call` com um nome de tool inexistente
- **THEN** o servidor SHALL responder com código `-32602`

### Requirement: Falhas recuperáveis e falhas internas

Erros de domínio recuperáveis SHALL ser devolvidos como conteúdo estruturado com os campos `motivo`, `detalhe` e `dica`, sem `isError`. Falhas internas não tratadas SHALL ser devolvidas com `isError` verdadeiro, sem derrubar o servidor.

Após uma falha interna, o servidor SHALL permanecer apto a atender novas chamadas.

#### Scenario: Erro de domínio é resultado estruturado

- **WHEN** uma tool não encontra dados para a data solicitada
- **THEN** o resultado SHALL conter `motivo`, `detalhe` e `dica`
- **THEN** o resultado NÃO SHALL conter `isError`

#### Scenario: Falha interna não derruba o servidor

- **WHEN** uma tool lança uma exceção não tratada
- **THEN** o resultado SHALL conter `isError` verdadeiro
- **THEN** uma chamada seguinte SHALL ser atendida normalmente

### Requirement: Cancelamento de requisições

O servidor SHALL suportar a notificação `notifications/cancelled`, referenciando o identificador de uma requisição em andamento. Ao receber o cancelamento, o servidor SHOULD interromper o trabalho e NÃO SHALL enviar resposta para a requisição cancelada. Cancelamentos de requisições desconhecidas ou já concluídas SHALL ser ignorados.

#### Scenario: Requisição cancelada não recebe resposta

- **WHEN** o cliente envia `notifications/cancelled` para uma requisição em andamento
- **THEN** o servidor SHALL interromper o processamento quando possível
- **THEN** o servidor NÃO SHALL enviar resposta para aquela requisição

#### Scenario: Cancelamento desconhecido é ignorado

- **WHEN** o cliente cancela um identificador que não está em andamento
- **THEN** o servidor SHALL ignorar a notificação
- **THEN** o servidor SHALL continuar atendendo outras requisições

### Requirement: Somente leitura durante o atendimento

Durante o atendimento, o servidor MCP SHALL apenas ler o cache local e as configurações locais da aplicação. O servidor NÃO SHALL consultar a B3 ou a CVM, baixar dados, extrair dados ou escrever estado.

A preparação opcional executada antes do atendimento NÃO SHALL ser acessível pelo protocolo. As tools NÃO SHALL gravar arquivos nem alterar o cache.

#### Scenario: Nenhum acesso à rede durante o atendimento

- **WHEN** uma tool é chamada
- **THEN** o servidor NÃO SHALL fazer requisições à B3 ou à CVM
- **THEN** o servidor SHALL usar apenas dados locais já presentes no cache

#### Scenario: Nenhuma escrita de estado

- **WHEN** uma tool é chamada
- **THEN** o servidor NÃO SHALL criar, alterar ou remover arquivos de cache, settings ou log

#### Scenario: Cache vazio não dispara download

- **WHEN** uma tool é chamada e não há dados em cache
- **THEN** o servidor SHALL devolver erro de domínio recuperável
- **THEN** o servidor NÃO SHALL baixar dados

### Requirement: Bridge de compatibilidade legada por conexão

O servidor SHALL ativar o modo legado quando a primeira mensagem da conexão `stdio` for `initialize`, mantendo-o fixo pelo tempo de vida do processo. Nesse modo, `notifications/initialized` SHALL ser aceita sem resposta e `tools/list` e `tools/call` SHALL ser atendidos sem exigir `_meta` do cliente.

#### Scenario: Initialize legado ativa a bridge

- **WHEN** o cliente envia `initialize` como primeira requisição da conexão
- **THEN** o servidor SHALL entrar em modo legado e responder com um resultado `initialize` válido
- **THEN** a conexão SHALL permanecer em modo legado nas requisições seguintes

#### Scenario: Notificação initialized não recebe resposta

- **WHEN** o cliente em modo legado envia `notifications/initialized`
- **THEN** o servidor SHALL aceitar a notificação
- **THEN** o servidor NÃO SHALL escrever resposta para ela em `stdout`

#### Scenario: Conexão moderna não ativa a bridge

- **WHEN** a primeira requisição da conexão contém `_meta` moderno válido
- **THEN** o servidor SHALL permanecer no modo moderno `2026-07-28`

### Requirement: Negociação de versão no initialize legado

O `initialize` legado SHALL negociar contra as versões legadas suportadas `2024-11-05`, `2025-03-26`, `2025-06-18` e `2025-11-25`. Versão solicitada suportada SHALL ser respondida igual; versão não suportada SHALL receber `result` válido com `2025-11-25`, sem encerrar o servidor. A resposta SHALL conter `protocolVersion`, `capabilities.tools` e `serverInfo`.

#### Scenario: Versão legada suportada é preservada

- **WHEN** o cliente envia `initialize` com `protocolVersion` igual a uma das versões legadas suportadas
- **THEN** o resultado SHALL conter a mesma `protocolVersion` solicitada
- **THEN** o resultado SHALL conter `capabilities.tools` e `serverInfo`

#### Scenario: Versão legada não suportada é negociada para a mais recente

- **WHEN** o cliente envia `initialize` com versão fora da allowlist legada
- **THEN** o servidor SHALL responder com resultado `initialize` válido contendo `protocolVersion` igual a `2025-11-25`
- **THEN** o servidor NÃO SHALL responder `-32022`
- **THEN** o processo SHALL continuar ativo e apto a atender novas requisições

### Requirement: Tradução de métodos legados

Em modo legado, o servidor SHALL atender `tools/list` e `tools/call` usando o mesmo catálogo e os mesmos handlers do protocolo moderno, fornecendo internamente as capabilities capturadas do cliente. O servidor SHALL responder `ping` com resultado vazio, rejeitar tool desconhecida com `-32602` e método desconhecido com `-32601`.

#### Scenario: Listagem de tools em modo legado

- **WHEN** o cliente em modo legado envia `tools/list` sem `_meta`
- **THEN** o servidor SHALL devolver o mesmo catálogo determinístico de tools do modo moderno

#### Scenario: Chamada de tool em modo legado

- **WHEN** o cliente em modo legado envia `tools/call` com tool e argumentos válidos sem `_meta`
- **THEN** o servidor SHALL executar a tool e devolver o resultado estruturado correspondente

#### Scenario: Ping legado

- **WHEN** o cliente em modo legado envia `ping`
- **THEN** o servidor SHALL responder com resultado vazio

#### Scenario: Tool desconhecida em modo legado

- **WHEN** o cliente em modo legado envia `tools/call` com tool inexistente
- **THEN** o servidor SHALL responder com código `-32602`

### Requirement: Envelopes de resposta no modo legado

Em modo legado, os resultados SHALL omitir campos exclusivos do protocolo moderno `2026-07-28`, como `resultType` e metadados modernos por resultado. Resultados de `tools/call` SHALL preservar `content` e `structuredContent`; erros de domínio recuperáveis SHALL conter `motivo`, `detalhe` e `dica` sem `isError`, e falhas internas não tratadas SHALL usar `isError` verdadeiro sem derrubar o servidor.

#### Scenario: Resultado legado sem campos modernos

- **WHEN** o cliente em modo legado recebe um resultado de `tools/list` ou `tools/call`
- **THEN** o resultado NÃO SHALL conter `resultType`
- **THEN** o resultado de `tools/call` SHALL conter `content` e `structuredContent`

#### Scenario: Erro recuperável em envelope legado

- **WHEN** uma tool em modo legado retorna erro de domínio recuperável
- **THEN** o resultado SHALL conter `motivo`, `detalhe` e `dica`
- **THEN** o resultado NÃO SHALL conter `isError`

#### Scenario: Falha interna em modo legado não derruba o servidor

- **WHEN** uma tool em modo legado lança exceção não tratada
- **THEN** o resultado SHALL conter `isError` verdadeiro
- **THEN** uma chamada seguinte SHALL ser atendida normalmente
