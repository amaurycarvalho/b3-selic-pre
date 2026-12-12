# Tasks

## 1. Núcleo compartilhado (depende de add-m2-monetary-tab)

- [x] 1.1 Confirmar a API de `application/m2/` e do controller da change anterior; verificar com os testes existentes de M2 passando.
- [x] 1.2 Adicionar `normalize_base100` em `application/m2/series.py` (ou reutilizar a existente) e usá-la na GUI; verificar com teste de primeiro ponto 100 e proporcionalidade.
- [x] 1.3 Criar `application/m2/export.py` com CSV (`;`, datas ISO, `DATA;VALOR;UNIDADE;ORIGEM;METODO`), JSON e datas indisponíveis; verificar com testes de formato e de janela parcialmente vazia.

## 2. CLI

- [x] 2.1 Adicionar o subcomando `m2` em `presentation/cli_parser.py` com `--inicio`, `--fim`, `--janela`, `--formato`, `--indicadores`, `--base-100`, `--saida`, `--no-cache` e `--atualizar`; verificar com teste de parsing e ajuda.
- [x] 2.2 Implementar `presentation/cli_m2.py` (cache-only por padrão, refresh em `--atualizar`/`--no-cache`, janela e saída); verificar com testes de janela padrão 1a, rede desligada e código de erro.
- [x] 2.3 Ligar `build_m2_services(...)` em `presentation/cli.py`; verificar com teste de composição e execução de `m2` sem rede.
- [x] 2.4 Verificar CSV/JSON, `--base-100`, nomes padrão e `--saida` inválido; garantir códigos `1`/`2` conforme spec.

## 3. MCP

- [x] 3.1 Criar `presentation/mcp/m2_tool_inputs.py` validando `janela`, `formato` e `base100`; verificar com testes de valores válidos e `InvalidParams`.
- [x] 3.2 Implementar `presentation/mcp/m2_handlers.py` com `m2_serie`, `m2_indicadores` e `m2_exportar` lendo apenas cache; verificar com testes de série, indicadores, exportação e erro `sem_dados`.
- [x] 3.3 Registrar as tools no `catalog.py`, `tools.py` e `dispatch.py` e injetar `m2_services` no contexto; verificar com teste de catálogo e dispatch.
- [x] 3.4 Verificar paginação com `nextCursor`, base 100 e lista de datas indisponíveis.

## 4. Integração e validação

- [x] 4.1 Rodar `make lint`, `make complexity` e os testes de CLI, MCP e M2; corrigir falhas.
- [x] 4.2 Rodar `openspec validate add-m2-cli-mcp --strict`; corrigir avisos.

## Workflow follow-up

- Implementar somente após `add-m2-monetary-tab` estar mergeada.
- Revisar o diff e abrir o pull request conforme o fluxo de squash merge.
- Arquivar a change após o merge e a validação dos specs.
