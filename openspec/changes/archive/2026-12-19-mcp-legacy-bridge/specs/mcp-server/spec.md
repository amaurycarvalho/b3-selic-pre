# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
