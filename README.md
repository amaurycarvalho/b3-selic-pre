# b3-selic-pre

Apresenta a curva futura de juros (taxa referencial SELIC) conforme a B3, movimentos do mercado do Tesouro Direto, curva do Dólar e Ouro, inflação monetária (indice agregado M2) e o nível das Reservas Internacionais.

[![Spec-Driven Development](https://img.shields.io/badge/SDD-OpenSpec-yellow)](openspec/specs/project-constitution/spec.md)

---

## 📊 Funcionalidades

- Interface gráfica em abas para consultar SELIC Pré, Tesouro Direto, Dólar e Ouro (Câmbio e Reserva), Reservas Internacionais, Monetário (M2), Feriados e Sobre.
- Curva SELIC Pré da B3 com gráficos de curva, evolução histórica com janela (30 dias a Tudo) e amostragem (Semanal, Fibonacci, Quinzenal, Mensal, Aleatório e Mediana) sobre o cache, visão 3D, análise automática em linguagem simples, cópia e exportação.
- Tesouro Direto com vendas, recompras, cupons, vencimentos, estoque e apetite do mercado por família de título, incluindo gráficos de participação e evolução.
- Dólar e ouro com histórico de 12 meses, cenário estatístico, base 100, retrações de Fibonacci e sinais de política cambial.
- Reservas Internacionais do Brasil com série diária do BCB, janelas de 12 meses ou 3 anos, indicadores de tendência e aviso de defasagem.
- Agregado monetário M2 do BCB com janelas de 6 meses a 10 anos, base 100 e indicadores de crescimento.
- Calendário de feriados nacionais da ANBIMA para verificar dias úteis e explicar ajustes de data.
- Linha de comando para consultar, atualizar e exportar todos os dados, além de criar atalho no desktop.
- Servidor MCP somente leitura para agentes de IA e outras ferramentas externas usarem o cache local.
- Cache local em disco, registro de logs, exportação em CSV/JSON e carregamento em segundo plano para o aplicativo abrir rapidamente.

---

## 🧑‍💻 Para Usuários

### Como Instalar

Baixe o binário da plataforma desejada na [página de releases](https://github.com/amaurycarvalho/b3-selic-pre/releases):

| Plataforma | Arquivo                    |
| ---------- | -------------------------- |
| Linux      | `b3-selic-pre-linux`       |
| Windows    | `b3-selic-pre-windows.exe` |
| macOS      | `b3-selic-pre-macos`       |

### Como Usar

Substitua `b3-selic-pre-linux` pelo nome do arquivo da sua plataforma.

```bash
./b3-selic-pre-linux                              # interface gráfica
./b3-selic-pre-linux gui                          # interface gráfica
./b3-selic-pre-linux consultar --data 2026-06-10  # curva curta
./b3-selic-pre-linux consultar --data 2026-06-10 --curva longa
./b3-selic-pre-linux atualizar --data 2026-06-10   # carrega evolução e análise
./b3-selic-pre-linux exportar --curva ambas --analise --saida exports/
./b3-selic-pre-linux tesouro --titulo Selic --agregar
./b3-selic-pre-linux tesouro --json --saida exports/
./b3-selic-pre-linux tesouro-resgates --tipo cupom --agregar
./b3-selic-pre-linux tesouro-estoque --mes 2026-08 --json
./b3-selic-pre-linux mercado --formato json
./b3-selic-pre-linux mercado --prever --saida exports/
./b3-selic-pre-linux reservas --janela 3a --formato json
./b3-selic-pre-linux reservas --atualizar --saida exports/
./b3-selic-pre-linux diagnostico                   # diagnóstico SQLite em JSON
./b3-selic-pre-linux criar-atalho                  # criar atalho no desktop (Linux)
./b3-selic-pre-linux --help                       # exibir ajuda
./b3-selic-pre-linux --version                    # exibir versão
```

### Linha de Comando

A CLI usa subcomandos de verbo. Os principais são:

| Comando            | Uso                                                                                                                                                                                           |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `consultar`        | Consulta as taxas de uma data (`--curva curta\|longa\|ambas`).                                                                                                                                |
| `atualizar`        | Carrega a evolução da curva e imprime a análise determinística.                                                                                                                               |
| `exportar`         | Exporta curvas, análise e/ou log da aplicação.                                                                                                                                                |
| `tesouro`          | Consulta vendas do Tesouro Direto (`--titulo`, `--inicio`, `--fim`, `--agregar`, `--json`, `--no-cache`, `--saida`).                                                                          |
| `tesouro-resgates` | Consulta recompras, cupons e vencimentos (`--tipo`, `--titulo`, `--inicio`, `--fim`, `--agregar`, `--json`, `--no-cache`, `--saida`).                                                         |
| `tesouro-estoque`  | Consulta o estoque mensal (`--titulo`, `--inicio`, `--fim`, `--mes`, `--agregar`, `--json`, `--no-cache`, `--saida`).                                                                         |
| `mercado`          | Consulta ou exporta dólar e ouro (`--ativo`, `--inicio`, `--fim`, `--resolucao`, `--prever`, `--formato`, `--saida`, `--no-cache`, `--atualizar`).                                            |
| `reservas`         | Consulta ou exporta as reservas internacionais do BCB SGS 13621 (`--inicio`, `--fim`, `--janela`, `--formato`, `--indicadores`, `--saida`, `--no-cache`, `--atualizar`).                      |
| `m2`               | Consulta ou exporta o agregado monetário M2 do BCB (`--inicio`, `--fim`, `--janela 6m\|1a\|3a\|5a\|10a`, `--formato`, `--indicadores`, `--base-100`, `--saida`, `--no-cache`, `--atualizar`). |
| `feriados`         | Lista, consulta ou exporta o calendário de feriados nacionais da ANBIMA (`--ano`, `--data`, `--formato`, `--saida`, `--atualizar`).                                                           |
| `diagnostico`      | Exibe em JSON o diagnóstico efetivo do SQLite (alias `diagnostico-sqlite`).                                                                                                                   |
| `mcp`              | Inicia o servidor MCP via `stdio`, somente leitura.                                                                                                                                           |
| `gui`              | Abre a interface gráfica (também é o padrão sem argumentos).                                                                                                                                  |
| `criar-atalho`     | Cria o atalho no desktop e no menu de aplicações.                                                                                                                                             |

Parâmetros comuns: `--data AAAA-MM-DD` (padrão: hoje), `--no-cache` e
`--curva curta|longa|ambas`. A sintaxe antiga (`--today`, `--yearly`, `--gui`,
`--create-shortcut` e data posicional) foi removida.

Os subcomandos `tesouro`, `tesouro-resgates` e `tesouro-estoque` consultam os
datasets do Tesouro Direto com filtros, agregação, saída CSV/JSON e exportação
via `--saida`. `tesouro` e `tesouro-resgates` usam por padrão os últimos 30 dias;
`tesouro-estoque` usa o último mês disponível. Cada recurso mantém CSV e
metadata próprios em `$XDG_CACHE_HOME/b3-selic-pre/tesouro/`.

O subcomando `mercado` lê apenas o cache por padrão (use `--atualizar` ou
`--no-cache` para consultar as fontes) e cobre os 12 meses anteriores à maior
data disponível. O ouro é derivado de `XAU/USD x USD/BRL / 31,1034768` e cada
ponto informa origem, método e horário de extração. O cache de mercado fica em
`$XDG_CACHE_HOME/b3-selic-pre/market/`.

O subcomando `reservas` consulta a série diária oficial BCB SGS 13621 (conceito
de liquidez, em US$ milhões), com janela padrão de 12 meses ou 3 anos. Sem
`--atualizar` nem `--no-cache`, lê apenas o cache local. O CSV usa
`DATA;VALOR;UNIDADE;ORIGEM;METODO`; o JSON inclui `janela`, `serie`,
`indicadores`, `origem` e `gerado_em`. Os artefatos padrão são
`reservas-serie.csv` e `reservas.json`.

O subcomando `m2` consulta o agregado monetário M2 do BCB (SGS 27810, com
fallback SGS 27842), em janelas de 6 meses a 10 anos, com opção `--base-100` e
indicadores de nível, variação mensal e de 12 meses. Os artefatos padrão são
`m2-serie.csv` e `m2.json`.

O subcomando `feriados` consulta o calendário de feriados nacionais da ANBIMA,
lista feriados por ano, informa se uma data é dia útil e exporta em CSV/JSON.

Consulte [Linha de Comando (CLI)](docs/misc/cli.md) para parâmetros, formatos de
exportação, regras de `--saida`, validação de data, logging e códigos de retorno.

### Persistência local (SQLite)

A fundação de persistência local usa um único banco SQLite versionado por
`PRAGMA user_version`, com conexão centralizada (`foreign_keys=ON`, `WAL`,
`busy_timeout=5000`), transações curtas, migrações append-only, backup via
`Connection.backup()`, verificação `PRAGMA integrity_check`, codec decimal exato
sem `float`, opções defensivas/limites e diagnóstico pela CLI
(`b3-selic-pre diagnostico`).

- **Banco**: `<data_base>/b3-selic-pre/database/b3-selic-pre.db`, onde
  `data_base()` segue a política XDG por plataforma (`$XDG_DATA_HOME` ou
  `~/.local/share` no Linux, `%LOCALAPPDATA%` no Windows,
  `~/Library/Application Support` no macOS). Backups em
  `<data_base>/b3-selic-pre/database/backups/` via `Connection.backup()`;
  restauração valida o backup e preserva o banco atual como `.pre-restore`.
- **SQLite (durável)**: Tesouro Direto, séries de mercado/Focus, reservas, M2,
  histórico SELIC Pré (`b3_selic_rates`), feriados (`holiday_years`, `holidays`)
  e carimbo do cache bruto (`raw_cache_state`). As migrações 1–4 são aditivas e
  a inicialização é lazy/migrada no primeiro uso; o histórico normalizado não é
  apagado automaticamente (exceto a janela de três anos do calendário).
- **Arquivos**: os caches brutos ficam em `$XDG_CACHE_HOME/b3-selic-pre/`
  (`rates/`, `tesouro/`, `market/raw/`, `calendar/`), fora do banco, junto com
  o artefato pré-calculado de mercado (`market/precomputed/`), settings e logs.
  Após a persistência verificada, os brutos têm TTL de graça de 30 dias (90
  dias para M2 e snapshots mensais) e podem ser removidos pelo housekeeping sob
  lock; após expirar, a recuperação depende do SQLite/backup. Reservas e M2 não
  usam artefatos derivados; o caminho padrão do Tesouro não grava nem lê
  snapshots analíticos JSON legados.
- **Portas e repositórios**: serviços de aplicação dependem de contratos
  `Protocol` em `src/b3_selic_pre/application/<domínio>/ports.py`; adaptadores
  ficam em `src/b3_selic_pre/infrastructure/persistence/repositories/` e são
  injetados pelas fábricas (`PersistenceFactory` e `build_*_services`, que
  aceitam `repository=...`). SQL e `sqlite3` não aparecem em `application`.
  Tesouro Direto, mercado/Focus, reservas, M2, taxas SELIC Pré e feriados são
  lidos repository-first por GUI, CLI e MCP, com fallback para os caches brutos
  válidos.

Detalhes de conexão/transação, migrações, backup/recuperação, escalas decimais,
limites/segurança e diagnóstico estão em
[docs/misc/persistence.md](docs/misc/persistence.md).

### Servidor MCP

O comando `b3-selic-pre mcp` inicia um servidor MCP via `stdio`, somente
leitura, para agentes externos consultarem curva, Tesouro Direto, mercado,
reservas, M2 e feriados usando o repositório SQLite local com backfill lazy e
fallback para o cache bruto.

```bash
./b3-selic-pre-linux mcp                 # atende usando o cache existente
./b3-selic-pre-linux mcp --atualizar     # carrega hoje antes de atender
./b3-selic-pre-linux mcp --data 2026-06-10
```

Durante o atendimento o servidor não acessa a B3/CVM e não grava estado. Ele
expõe as tools `data_referencia`, `consultar_curva`, `exportar_curva_curta`,
`exportar_curva_longa`, `analise`, `evolucao`, `estatisticas`, `listar_datas`,
`tesouro_vendas`, `tesouro_resgates`, `tesouro_estoque`, `mercado_serie`,
`mercado_previsao`, `mercado_indicadores`, `mercado_exportar`,
`reservas_serie`, `reservas_indicadores`, `reservas_exportar`, `m2_serie`,
`m2_indicadores`, `m2_exportar`, `feriados_listar`, `feriados_consultar` e
`feriados_exportar`. As tools de Tesouro, mercado, reservas, M2 e feriados leem
apenas o cache local; prepare-o antes com o subcomando de dados correspondente.
Detalhes de protocolo, tools e execução em Docker estão em
[Servidor MCP](docs/misc/mcp.md).

### Interface Gráfica

A janela principal organiza o conteúdo em abas:

- **SELIC Pré** (aba padrão): curva curta/longa, evolução histórica com
  comboboxes de janela (`30 dias` padrão, `60/90/180/360 dias` ou `Tudo`) e
  amostragem (`Semanal` padrão, `Fibonacci`, `Quinzenal`, `Mensal`,
  `Aleatório` ou `Mediana`) sobre o cache local, visão 3D e análise
  automática, com cópia de dados/gráfico e exportação.
- **Tesouro Direto**: sub-abas `Visão geral`, `Estoque` e `Apetite do mercado`,
  com gráficos de participação e evolução, toolbar, hover e texto orientativo.
- **Câmbio e Reserva**: sub-abas `Dólar e Ouro` e `Reservas Internacionais`.
  `Dólar e Ouro` traz histórico de 12 meses, cenário, sinais de política
  cambial, base 100 e retrações de Fibonacci. `Reservas Internacionais` traz a
  série diária do BCB, janelas de 12 meses ou 3 anos, médias móveis, regime e
  aviso de defasagem.
- **Monetário (M2)**: agregado monetário do BCB com janelas de 6 meses a 10
  anos, opção base 100 e indicadores de crescimento.
- **Feriados**: árvore de anos, meses e dias com o calendário nacional da
  ANBIMA e consulta de dias úteis.
- **Sobre**: informações do aplicativo, funcionalidades, comandos, servidor MCP
  e acesso ao repositório e logs.

Na evolução da curva, os comboboxes de janela e amostragem selecionam curvas do
repositório SQLite local (com backfill lazy do cache bruto válido e fallback
somente leitura), incluindo datas persistidas mais antigas na janela `Tudo`; a
carga das cinco datas atuais na B3 permanece inalterada. A cópia de dados e a
análise lateral continuam usando o histórico completo carregado.

As abas e sub-abas são construídas sob demanda, na primeira exibição. Na
primeira abertura, apenas o cache local é lido; use `Atualizar` para buscar
dados e `Ignorar cache` para forçar uma verificação condicional (`304` reutiliza
o cache). Os dados brutos de vendas, resgates e estoque continuam disponíveis
somente na CLI (`tesouro`, `tesouro-resgates`, `tesouro-estoque`), não na GUI.

Vide a [documentação](docs/misc/panels.md) da interface, com indicadores e parametrizações disponíveis.

---

## 👨‍🔧 Para Desenvolvedores

Consulte [CONTRIBUTING.md](CONTRIBUTING.md) para configuração do ambiente, build, quality gate, mutation testing, uso local, Conventional Commits, trailers, Squash and Merge, histórico linear da `main` e processo de release com release-please.

---

## 🧭 Fontes de Dados

A aplicação consulta fontes públicas da B3, do Tesouro Transparente, do Banco
Central (BCB SGS e Focus), da ANBIMA e do Yahoo Finance para ouro, sem
autenticação nem telemetria. URLs, payloads, paginação, retry, cache e riscos
estão documentados em [Fontes de dados externas](docs/misc/datasources.md).

---

## 📚 Saiba Mais

- [Repositório do projeto](https://github.com/amaurycarvalho/b3-selic-pre)
- [Releases com binários pré-compilados](https://github.com/amaurycarvalho/b3-selic-pre/releases)
- [Taxas referenciais na B3 - Selic x pré](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/consultas/mercado-de-derivativos/precos-referenciais/taxas-referenciais-bm-fbovespa/)
