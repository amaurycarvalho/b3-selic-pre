# Design

## Context

Ver `proposal.md` e a change `add-m2-monetary-tab`. Esta change depende da API
headless introduzida lá: `application/m2/` (config, parsing, series, indicadores
e payloads), `infrastructure/m2/factory.py` com namespace `m2` e o controller
`presentation/monetario_tab.py`.

O projeto já tem o padrão completo em reservas:

- CLI: `presentation/cli_reserves.py` + parser em `cli_parser.py` + wiring em
  `presentation/cli.py`.
- MCP: `presentation/mcp/reserves_handlers.py`, `reserves_tool_inputs.py`,
  entradas no `catalog.py`, mapa em `tools.py` e `dispatch.py`.
- Exportação: funções puras em `application/reserves/export.py` e
  `application/market/export.py`.

## Goals / Non-Goals

**Goals:**

- Expor o M2 por CLI e MCP reutilizando exatamente o mesmo cálculo e cache da
  GUI, sem duplicar regra de negócio.
- Manter as tools MCP somente leitura, como as demais séries.

**Non-Goals:**

- Alterar a aba `Monetário` (change anterior).
- Criar novas fontes ou regras de indicadores.
- Fazer as tools MCP acessarem a rede.

## Decisions

### Subcomando `m2`

Nome curto e alinhado ao título "M2"/aba "Monetário". Alternativa descartada:
`monetario`, mais longo e redundante com a série. O parser reutiliza
`JANELAS_M2`, `FORMATOS` e os helpers de data de `cli_commands`.

O handler `presentation/cli_m2.py` segue `cli_reserves.py`: valida datas, carrega
`load_cache_only` ou `refresh` conforme `--atualizar`/`--no-cache`, aplica a
janela e grava via `write_artifacts`. A composição em `presentation/cli.py`
passa a construir `build_m2_services(calendar=...)`.

### Base 100 compartilhada

A normalização base 100 vira uma função pura em `application/m2/series.py`
(ex.: `normalize_base100(points)`), usada pela GUI, pela CLI e pelo MCP. Isso
evita três implementações divergentes. Alternativa descartada: normalizar apenas
na apresentação, o que obrigaria CLI e MCP a reimplementar.

### Exportação no núcleo da aplicação

`application/m2/export.py` fornece CSV e JSON a partir do payload, mais a lista
de datas indisponíveis, espelhando `application/reserves/export.py`. A CLI e as
tools MCP apenas orquestram. Alternativa descartada: formatar dentro dos
handlers, que duplicaria regras de coluna e de número.

### Tools MCP somente leitura

`m2_serie`, `m2_indicadores` e `m2_exportar` leem apenas o cache (sem rede) e,
quando vazio, devolvem erro de domínio `sem_dados` orientando
`b3-selic-pre m2 --atualizar`. Reutilizam `paginate`, o envelope de erros e o
contexto injetado (`m2_services`) já usado por reservas.

Validação de entrada em `presentation/mcp/m2_tool_inputs.py` (janela, formato,
`base100` booleano), no mesmo estilo de `reserves_tool_inputs.py`.

### Specs de CLI e MCP

Não há capability nova: os comportamentos entram como requisitos ADDED em
`cli-interface` e `mcp-tools`, exatamente como as séries de reservas.

## Risks / Trade-offs

- **Dependência de `add-m2-monetary-tab`** -> implementar somente após o archive
  ou após a API `application/m2/` estar disponível; os imports falham sem ela.
- **Divergência de nomes/assinaturas** -> alinhar os handlers à API real da
  change anterior na primeira tarefa e rodar os testes de contrato.
- **Base 100 com primeiro ponto zero** -> tratar divisão por zero devolvendo
  série vazia/erro de domínio, nunca `inf`.
- **Janela em cache vazio** -> mensagens orientam `--atualizar`, sem rede
  implícita.

## Migration Plan

- Sem migração de dados: reutiliza o cache `m2` da change anterior.
- Rollback: remover o subcomando/tools; o cache permanece válido para a GUI.

## Open Questions

Nenhuma pendente que altere specs, abordagem ou tarefas.
