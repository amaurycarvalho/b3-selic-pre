# Proposal

## Why

Clientes MCP legados, como o opencode, iniciam a conexão com o handshake `initialize`/`notifications/initialized` e depois enviam `tools/list` e `tools/call` sem o `_meta` por requisição exigido pela revisão `2026-07-28`. Hoje o servidor rejeita `initialize` com `-32601`, então esses clientes exibem erro de conexão e não conseguem usar nenhuma das 24 tools, embora chamadas diretas com `_meta` funcionem. O servidor precisa ser dual-era: manter o protocolo moderno como padrão e ativar, por conexão, uma bridge de compatibilidade legada quando o cliente abrir com `initialize`.

## What Changes

- Aceitar o handshake legado `initialize` + `notifications/initialized` em uma conexão `stdio`, por uma bridge de compatibilidade limitada ao tempo de vida do processo/conexão, sem alterar o protocolo moderno `2026-07-28`.
- Negociar versões legadas contra uma allowlist com todas as revisões anteriores do padrão (`2024-11-05`, `2025-03-26`, `2025-06-18`, `2025-11-25`): versão suportada é devolvida igual; versão não suportada recebe um `initialize` `result` válido com a versão legada mais recente suportada (`2025-11-25`), conforme a regra normativa de Version Negotiation, sem derrubar o processo.
- Traduzir métodos legados (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `notifications/cancelled`) para o núcleo existente, injetando internamente `_meta` por requisição com as capabilities capturadas do cliente.
- Emitir envelopes compatíveis com o modo legado, omitindo campos exclusivos de `2026-07-28` (`resultType` e metadados modernos por resultado) e preservando `content`, `structuredContent` e erros recuperáveis sem `isError`.
- Preservar o comportamento moderno quando a conexão já tiver usado metadados de requisição: `server/discover`, validação obrigatória de `_meta`, `-32022` para versão não suportada, `-32602` para metadados ausentes/inválidos e `-32601` nomeando `2026-07-28` para `initialize` enviado após uma requisição moderna.
- Atualizar a especificação `mcp-server`, a documentação e os testes para os dois modos.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `mcp-server`: o servidor passa a ser dual-era, aceitando handshake legado por bridge de conexão com negociação de versões legadas, envelopes legados e preservação do protocolo moderno `2026-07-28`.

## Impact

- Código: `src/b3_selic_pre/presentation/mcp/protocol.py`, `dispatch.py` e `server.py`.
- Documentação: `docs/misc/mcp.md` e a especificação `openspec/specs/mcp-server/spec.md`.
- Testes: `tests/test_mcp_server.py` (incluindo os casos que hoje exigem rejeição de `initialize`).
- Fora de escopo: `search_source`, diretório vazio, confinamento de paths/NUL, `invalid_path` e mudança de erros de validação para `ok: false` não existem neste repositório e não fazem parte desta change.
- Sem novas dependências; o servidor continua usando apenas a biblioteca padrão e somente leitura durante o atendimento.
