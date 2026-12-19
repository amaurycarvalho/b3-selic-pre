# Design

## Context

Ver `proposal.md` para a motivação. Hoje `McpServer` (`presentation/mcp/server.py`) trata cada mensagem de forma stateless: `Dispatcher.dispatch` (`presentation/mcp/dispatch.py`) rejeita `initialize` com `-32601` antes de validar `_meta`, e `protocol.validate_meta` (`presentation/mcp/protocol.py`) exige `protocolVersion` e `clientCapabilities` em toda requisição moderna. O transporte é `stdio` com JSON-RPC por linha e threads por requisição, com cancelamento por `notifications/cancelled`.

A especificação MCP `2026-07-28` (Versioning and Compatibility) permite servidor dual-era: requisição com `_meta` moderno é atendida stateless; `initialize` seleciona semântica legada com escopo no processo `stdio`. A revisão legada `2025-11-25` (e anteriores) define Version Negotiation no `initialize`: se a versão pedida é suportada, responder a mesma; caso contrário, responder outra versão suportada (de preferência a mais recente), cabendo ao cliente desconectar se não a suportar.

## Goals / Non-Goals

**Goals:**
- Adicionar estado de modo por conexão (`modern`/`legacy`) sem quebrar o caminho stateless moderno.
- Negociar as quatro revisões legadas e traduzir os métodos legados para o núcleo existente.
- Moldar envelopes legados sem `resultType`/metadados modernos e preservar os campos de conteúdo e erro já usados.

**Non-Goals:**
- Implementar recursos/sampling/roots/prompts legados ou transportes além de `stdio`.
- Alterar o catálogo de tools, handlers ou o contrato de dados das tools.
- Adicionar validação de paths, `search_source` ou mudar erros de validação para `ok: false` (fora do repositório).

## Decisions

### Modo por conexão detectado na primeira mensagem
`McpServer` mantém um objeto de sessão/bridge com `mode` inicial `None` e lock próprio. A primeira mensagem útil decide o modo: `initialize` → `legacy`; qualquer requisição com `_meta` moderno → `modern`. Depois de `modern`, `initialize` continua recebendo `-32601` nomeando `2026-07-28`. Depois de `legacy`, o modo permanece legado. Alternativa descartada: detectar modo a cada requisição, o que permitiria mistura incoerente e violaria o escopo de conexão descrito na especificação.

### `initialize` legado tratado antes da validação de metadados modernos
O despacho legado ocorre antes de `protocol.validate_meta`, pois o handshake legado não possui `_meta`. A negociação usa allowlist `LEGACY_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")`: versão presente → mesma versão; versão ausente/inválida → `2025-11-25` em `result` válido, sem `-32022`. Alternativa descartada: retornar `-32022` ou `-32602` para versão desconhecida, que contraria a regra normativa de Version Negotiation do `initialize`.

### Tradução interna com `_meta` sintético
Em modo legado, `tools/list` e `tools/call` são traduzidos para o `Dispatcher` injetando internamente `_meta` com a versão moderna `2026-07-28` e as capabilities capturadas do `initialize` (ou `{}` se ausentes), preservando o núcleo de validação atual. A versão legada fica registrada na sessão apenas para moldar a resposta. Alternativa descartada: ensinar `validate_meta` a aceitar versões legadas, espalhando semântica legada pelo núcleo moderno.

### Envelopes moldados por modo
`protocol` ganha construtores/transformadores legados que removem `resultType` e `_meta.io.modelcontextprotocol/serverInfo` dos resultados de `tools/list`/`tools/call`, mantendo `content`, `structuredContent` e o tratamento de erro recuperável (`motivo`/`detalhe`/`dica`, sem `isError`) e falha interna (`isError: true`). `initialize` legado devolve `protocolVersion`, `capabilities: {"tools": {}}`, `serverInfo` e `instructions`. Alternativa descartada: devolver o mesmo envelope moderno no modo legado, que expõe campos desconhecidos por clientes legados.

### Conjunto mínimo de métodos legados
Modo legado atende `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call` e `notifications/cancelled` (já existente). Notificações sem `id` não geram resposta; método desconhecido retorna `-32601`; tool desconhecida retorna `-32602`. `server/discover` permanece uma RPC moderna; em conexão legada não é anunciado como capability.

## Risks / Trade-offs

- [Cliente legado envia `protocolVersion` ausente ou não string no `initialize`] → negociar para `2025-11-25` como versão segura mais recente, registrando aviso em `stderr`, sem derrubar o processo.
- [Mistura de mensagens modernas e legadas na mesma conexão] → o modo `legacy` é fixo após `initialize`; requisições modernas subsequentes continuam sendo tratadas pelo caminho legado com capabilities sintéticas, evitando alternância de era.
- [Concorrência entre threads de requisição e mudança de modo] → proteger a sessão com lock e capturar o modo no início do processamento de cada mensagem.
- [Divergência entre especificação e testes existentes] → atualizar o teste que exige rejeição de `initialize` e cobrir explicitamente moderno, legado e negociação de versão.
