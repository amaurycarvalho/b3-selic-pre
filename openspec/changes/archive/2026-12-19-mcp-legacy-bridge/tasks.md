# Tasks

## 1. Protocolo e negociação legada

- [x] 1.1 Adicionar em `presentation/mcp/protocol.py` a allowlist `LEGACY_VERSIONS` (`2024-11-05`, `2025-03-26`, `2025-06-18`, `2025-11-25`) e o construtor de resultado `initialize` legado (`protocolVersion`, `capabilities.tools`, `serverInfo`, `instructions`), negociando versão suportada igual e versão desconhecida para `2025-11-25`; verificar com testes unitários em `tests/test_mcp_server.py` cobrindo cada versão suportada e uma versão desconhecida.
- [x] 1.2 Adicionar transformadores de envelope legado em `presentation/mcp/protocol.py` que omitam `resultType` e `_meta.io.modelcontextprotocol/serverInfo` mantendo `content`, `structuredContent` e o tratamento de erro recuperável/falha interna; verificar com testes unitários do envelope legado.

## 2. Bridge de conexão e tradução de métodos

- [x] 2.1 Criar em `presentation/mcp/server.py` o estado de sessão por conexão com modo `modern`/`legacy`, detecção na primeira mensagem e lock de proteção; verificar com teste que `initialize` ativa o modo legado e que uma primeira requisição com `_meta` mantém o modo moderno.
- [x] 2.2 Tratar `initialize` legado antes da validação de metadados modernos em `presentation/mcp/dispatch.py`, mantendo `-32601` nomeando `2026-07-28` apenas quando `initialize` chega depois de requisição moderna; verificar com testes de ordem moderno→`initialize` e `initialize`→uso legado.
- [x] 2.3 Traduzir em modo legado `notifications/initialized` (sem resposta), `ping` (resultado vazio), `tools/list`, `tools/call` (com `_meta` sintético usando capabilities capturadas) e rejeições `-32601`/`-32602`; verificar com testes que chamam `tools/list` e `tools/call` legados sem `_meta` e conferem o mesmo catálogo/resultado estruturado do modo moderno.

## 3. Documentação e validação

- [x] 3.1 Atualizar `docs/misc/mcp.md` para documentar o servidor dual-era, a allowlist de versões legadas, a negociação no `initialize` (incluindo versão desconhecida → `2025-11-25`) e a preservação do protocolo moderno `2026-07-28`; verificar revisando os exemplos e a seção de versionamento/erros contra os testes.
- [x] 3.2 Rodar `make lint`, `make complexity` e `pytest tests/test_mcp_server.py`; corrigir qualquer falha e confirmar que o teste de `initialize` moderno reflete o novo comportamento.
