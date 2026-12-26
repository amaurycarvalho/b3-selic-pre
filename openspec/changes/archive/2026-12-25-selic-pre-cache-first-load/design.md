# Design

## Context

Ver `proposal.md` para a motivação. Hoje `presentation/gui/fetch.py` valida a data
com `validate_query_date` (que impõe 30 dias e é compartilhada com CLI e MCP),
resolve o dia útil e chama `fetch_rates_for_date(..., force=True)`. Em erro,
`handle_fetch_error` limpa o gráfico. O cliente já faz leitura repository-first
com fallback para cache bruto e TTL apenas na data corrente, mas:

- `DiskCache.get` trata entrada expirada como miss mesmo em `read_only=True`;
- não há consulta somente-leitura da data em cache mais recente anterior;
- `validate_query_date` mistura formato, data futura e janela de download;
- a barra de status comporta uma única mensagem e a evolução ativa dispara busca
  histórica automática que pode sobrescrever essa mensagem.

Restrições de arquitetura: `application` não importa `presentation`,
`infrastructure`, Tkinter, matplotlib nem rede; `presentation` pode importar
`domain`/`application`; testes de UI têm orçamento fechado, então a política deve
ser exercitada headless.

## Goals / Non-Goals

**Goals:**

- Extrair a política de carga da aba `SELIC Pré` para módulos headless testáveis.
- Reutilizar os mecanismos existentes de TTL, repository-first e validação de
  completude sem duplicar regras.
- Garantir que leituras de fallback e sugestão não alterem cache nem acessem a
  rede.
- Manter o comportamento da CLI e do MCP inalterado.

**Non-Goals:**

- Não mudar a seleção de fonte da B3, paginação, retry ou persistência.
- Não criar UI nova para seleção de sugestão; a sugestão é textual na statusbar.
- Não adicionar refresh forçado na GUI; `--no-cache` da CLI continua sendo o
  caminho de atualização forçada.

## Decisions

### 1. Validação separada por responsabilidade

`validate_query_date` permanece com a semântica atual para CLI e MCP. Para a nova
política, a aplicação passa a oferecer helpers puros separados:

- validação de formato e rejeição de data futura (sempre);
- verificação da janela de download de 30 dias (aplicada só quando não há cache).

Assim, uma data passada com cache pode ser exibida além dos 30 dias sem alterar
os contratos da CLI/MCP.

Alternativa descartada: adicionar um parâmetro `allow_old_if_cached` em
`validate_query_date`; misturaria validação de data com I/O de cache e obrigaria
CLI/MCP a conhecer cache só para manter compatibilidade.

### 2. Política de carga como caso de uso headless

Criar um serviço headless em `application/selic_pre/` que recebe um gateway de
taxas (protocolo com leitura de snapshot, busca e listagem somente-leitura de
datas) e devolve um resultado estruturado, por exemplo:

- `CACHED`: registros servidos do cache válido;
- `FETCHED`: registros baixados e persistidos;
- `OLD_DATE`: data passada sem cache fora da janela de download;
- `OFFLINE_STALE_CACHE`: falha de conexão com cache expirado de hoje exibível;
- `OFFLINE_SUGGESTION`: falha de conexão com sugestão de data anterior;
- `OFFLINE_ONLY`: falha de conexão sem cache nem sugestão.

O resultado carrega registros, data de referência, origem, timestamp do cache
(quando houver), sugestão e detalhe do erro. A redação final das mensagens fica
em helper headless de `presentation`, e a GUI apenas aplica estado, gráfico e
mensagem. Isso mantém regras de data/histórico fora do Tk e permite testar todos
os ramos sem display, respeitando o orçamento de testes de UI.

Alternativa descartada: embutir a árvore de decisão no `FetchMixin`; ficaria
difícil de testar sem Tk e misturaria política com widgets.

### 3. Data de referência resolvida e "hoje" consistente

A política usa a data resolvida pelo calendário (como a aba já exibe) e o mesmo
conceito de data corrente usado pelo cache (`datetime.now(UTC).date()`), injetado
como `today` para testes. Fim de semana/feriado resolvido para dia útil anterior
cai naturalmente na regra de data passada.

### 4. Leituras somente-leitura no cache

Adicionar ao cache/cliente operações somente-leitura:

- **Snapshot local de uma data** com leitura repository-first e fallback para
  cache bruto, opcionalmente ignorando TTL. Para `allow_expired=False` mantém o
  TTL atual (só a data corrente expira); para `True` retorna entrada completa
  expirada sem remover, renomear ou alterar arquivos. Expõe metadados
  (`fetched_at`/`cached_at`) para a mensagem de fallback.
- **Listagem de datas em cache** que une datas já presentes no repositório e no
  cache bruto sem executar a importação lazy do repositório nem adquirir lock,
  ignorando TTL. Assim a sugestão não cria nem modifica arquivos.

Para a busca na B3 após um miss de snapshot, a política chama o método único de
busca existente (`force=False`), preservando seleção de fonte, completude,
persistência e rótulos de origem. O `fetch_rates_for_date` não valida janela de
30 dias, então a decisão de exibir cache antigo fica no caso de uso.

Alternativa descartada: reutilizar apenas `read_cached_rates`, que hoje (a) não
retorna entrada expirada de hoje e (b) aciona a reconstrução lazy do repositório.

### 5. Regra única de sugestão

A sugestão é sempre a maior data válida em cache estritamente anterior à data de
referência; para hoje sem cache isso equivale à data mais recente em cache. A
consulta não altera a data selecionada nem o gráfico; apenas compõe a mensagem.

Data passada sem cache e fora da janela de 30 dias não tenta download e mantém o
aviso de data muito antiga, acrescentando a mesma sugestão quando existe data
anterior em cache.

### 6. Fallback, status e evolução

- Apenas `CommunicationError` aciona fallback/sugestão. Erros de dados e de
  persistência seguem o tratamento atual (`handle_fetch_error`).
- Hoje com cache expirado: exibe os registros no gráfico e usa `msg_type="error"`
  na statusbar com texto combinando erro de conexão, aviso de exibição do cache
  e data/horário do cache com possível defasagem.
- O resultado marca `offline_fallback`; nesse estado a GUI não dispara a busca
  histórica automática da evolução, para não sobrescrever o aviso de conexão.
- Resultados `CACHED`/`OFFLINE_STALE_CACHE` atualizam `last_date` e
  `data_referencia` como um carregamento com dados, e exibem a origem `Cache`.

### 7. Sem refresh forçado na GUI

Buscar/F5/Enter passam a chamar a política cache-first, sem `force=True`. A CLI
continua com `--no-cache` e não é alterada. O usuário que quiser forçar
atualização dentro do TTL usa a CLI.

## Risks / Trade-offs

- **Cache antigo apresenta dado possivelmente revisado** → regra explícita do
  requisito; a mensagem de origem continua indicando cache.
- **Sem refresh forçado na GUI** → mitigação: `--no-cache` na CLI; se no futuro
  houver demanda, adicionar gesto explícito com confirmação.
- **Mensagem longa na statusbar** → manter texto conciso e testar conteúdo
  essencial (erro, aviso, data/horário, sugestão) em testes headless.
- **Supressão da evolução automática em fallback offline** → evita perder o aviso
  de conexão; o usuário pode acionar evolução novamente ao recuperar conexão.
- **Leituras somente-leitura não podem disparar importação lazy** → união direta
  de repositório e cache bruto cobre entradas ainda não importadas; fallback para
  cache bruto continua disponível.
- **"Hoje" em UTC** → comportamento já existente no cache e na validação;
  mantém-se consistente para não divergir do TTL persistido.

## Migration Plan

Mudança aditiva de código, sem migração de dados ou de cache. APIs existentes
mantêm seus contratos e defaults (`allow_expired=False`, listagem de datas
separada). Rollback é reverter a change; nenhum cache ou registro novo precisa ser
limpo.
