# Proposal

## Why

A aba `Monetário` implementada em `add-m2-monetary-tab` deixa o M2 disponível
apenas na GUI. A aplicação já expõe todas as demais séries por CLI e MCP; sem o
M2 nesses canais, automações e o servidor MCP ficam com uma lacuna no
acompanhamento monetário.

## What Changes

- Novo subcomando de CLI `m2`, com filtros de data, janela
  (`6m`, `1a`, `3a`, `5a`, `10a`, padrão `1a`), formato (`csv`/`json`),
  indicadores, `--base-100`, `--saida`, `--no-cache` e `--atualizar`.
- Novas tools MCP somente leitura `m2_serie`, `m2_indicadores` e `m2_exportar`,
  com paginação por cursor e leitura apenas do cache.
- Reuso integral de `application/m2/` e do controller/cache introduzidos em
  `add-m2-monetary-tab`; nenhuma nova fonte ou regra de cálculo.
- Dependência explícita: implementar **depois** de `add-m2-monetary-tab`.

## Capabilities

### New Capabilities
- Nenhuma. As capacidades de CLI e MCP já existem; apenas ganham o M2.

### Modified Capabilities
- `cli-interface`: novo subcomando `m2`, com filtros, janela, formatos e regras
  de saída/erro alinhados ao subcomando `reservas`.
- `mcp-tools`: novas tools `m2_serie`, `m2_indicadores` e `m2_exportar`,
  somente leitura de cache, com paginação e envelope de erros de domínio.

## Impact

- `presentation/cli_parser.py` e `presentation/cli_m2.py` (novo handler).
- `presentation/mcp/` (catálogo, handlers, inputs e dispatch).
- Reuso de `application/m2/` e do controller de `add-m2-monetary-tab`.
- Deltas de spec para `cli-interface` e `mcp-tools`.
- Testes headless de CLI e MCP, sem UI.
