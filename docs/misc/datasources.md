# Fontes de Dados Externas

Documentação das URLs, APIs e demais fontes externas consultadas pela aplicação
`b3-selic-pre` em tempo de execução.

## Escopo

Esta avaliação cobre todo acesso de rede realizado pela aplicação. O código-fonte
não usa SDKs, bibliotecas HTTP de terceiros nem serviços de telemetria: as fontes
externas são endpoints públicos da B3, do Tesouro Transparente, do Banco Central
(BCB SGS e Focus), da ANBIMA e do Yahoo Finance, acessados via `urllib.request`
em `src/b3_selic_pre/infrastructure/`.

A persistência local em SQLite, incluindo localização do banco, backup,
recuperação, codec decimal, validação de entradas externas antes da gravação e
política de retenção, está documentada em
[docs/misc/persistence.md](persistence.md). O histórico normalizado fica no
SQLite; os arquivos brutos baixados das fontes acima permanecem no cache
`$XDG_CACHE_HOME/b3-selic-pre/`, fora do banco, por um TTL de graça
pós-verificação (30 dias por padrão; 90 dias para M2 e snapshots mensais) e
podem ser removidos pelo housekeeping do domínio. Após a expiração, a
recuperação depende do SQLite/backup, sem recriação automática dos brutos.

| Fonte | Base URL | Uso | Autenticação |
| --- | --- | --- | --- |
| B3 `GetList` | `https://sistemaswebb3-derivativos.b3.com.br/` | Data corrente e fallback de datas passadas | Nenhuma |
| B3 `GetDownloadFile` | `https://sistemaswebb3-derivativos.b3.com.br/` | Fonte primária para datas passadas (CSV) | Nenhuma |
| Tesouro CKAN | `https://www.tesourotransparente.gov.br/ckan` | Descoberta dos datasets e das URLs dos CSVs | Nenhuma |
| Tesouro CSV | URL retornada pelo CKAN | Vendas, resgates e estoque do Tesouro Direto | Nenhuma |
| Tesouro BTD | `https://www.tesourotransparente.gov.br/publicacoes/` | Publicação BTD (XLSX) para sobrepor estoque mais recente | Nenhuma |
| B3 BDI | `https://arquivos.b3.com.br/bdi/table/` | Câmbio oficial (`HistoricalExchange`) e futuros DOL (`HistoricalPrice`) | Nenhuma |
| BCB SGS | `https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados` | Dólar (1), reservas internacionais (13621) e M2 (27810, fallback 27842) | Nenhuma |
| BCB Focus | `https://olinda.bcb.gov.br/olinda/servico/Expectativas/` | Expectativas anuais de câmbio (`ExpectativasMercadoAnuais`) | Nenhuma |
| Yahoo Finance | `https://query1.finance.yahoo.com/v8/finance/chart/GC=F` | Série XAU/USD do ouro para derivar R$/g | Nenhuma |
| ANBIMA | `https://www.anbima.com.br/feriados/fer_nacionais/{ano}.asp` | Calendário de feriados nacionais | Nenhuma |

Páginas do GitHub (releases, repositório) e a página pública de taxas da B3
citadas no `README.md` são apenas referências para o usuário; não são acessadas
pela aplicação.

## Base URL

Definida em `src/b3_selic_pre/domain/constants.py`:

```text
B3_BASE_URL = "https://sistemaswebb3-derivativos.b3.com.br/"
```

Ambos os endpoints ficam sob o prefixo `referenceRatesProxy/Search/` e usam
`HTTPS` com validação de certificado padrão do Python. Não há chave de API,
token, cookie de sessão nem credencial de qualquer tipo.

## Endpoint `GetList`

Usado para a **data corrente** e como **fallback** quando o `GetDownloadFile`
não retorna dados para uma data passada.

### URL

```text
{B3_BASE_URL}referenceRatesProxy/Search/GetList/{payload_base64}
```

O `{payload_base64}` é o JSON compacto do payload codificado em Base64 (UTF-8),
sem URL-encoding adicional. Construído em
`src/b3_selic_pre/infrastructure/b3_list.py`.

### Payload

| Campo | Tipo | Padrão | Descrição |
| --- | --- | --- | --- |
| `language` | string | `pt-br` | Idioma dos textos retornados |
| `id` | string | `SLP` | Identificador da taxa referencial SELIC Pré |
| `pageNumber` | int | `1` | Página solicitada (1-based) |
| `pageSize` | int | `20` | Registros por página |
| `date` | string | — | Data de referência em `YYYY-MM-DD` |

Exemplo de payload:

```json
{"language":"pt-br","id":"SLP","pageNumber":1,"pageSize":20,"date":"2026-06-10"}
```

### Resposta

JSON com a lista `results` e metadados de paginação no objeto `page`:

```json
{
  "results": [
    {"day252": 1, "day360": 1, "rate": "14,90"}
  ],
  "page": {
    "pageNumber": 1,
    "pageSize": 20,
    "totalRecords": 279,
    "totalPages": 14
  }
}
```

Regras de leitura implementadas:

- `results` é obrigatório e deve ser uma lista; caso contrário, erro de dados.
- Cada item deve conter `day252` (int), `day360` (int) e `rate` (string).
- Os metadados vêm de `page.totalRecords` e `page.totalPages`, com fallback de
  contagem para o campo legado `totalCount`.
- Se `totalPages` não vier, ele é calculado a partir de `totalRecords / pageSize`.
- O sistema busca todas as páginas de `1` até `totalPages`.
- `totalPages` acima de `DEFAULT_MAX_PAGES` (100) é rejeitado.
- A soma dos registros coletados é comparada com `totalRecords`; divergência gera
  falha de comunicação explícita (não retorna resultado parcial como sucesso).
- Página esperada vazia é repetida conforme a política de retry abaixo.

## Endpoint `GetDownloadFile`

Fonte **primária** para datas anteriores à data corrente. Retorna um arquivo CSV
codificado em Base64.

### URL

```text
{B3_BASE_URL}referenceRatesProxy/Search/GetDownloadFile/{payload_base64}
```

Construído em `src/b3_selic_pre/infrastructure/b3_download.py`.

### Payload

| Campo | Tipo | Padrão | Descrição |
| --- | --- | --- | --- |
| `language` | string | `pt-br` | Idioma dos textos retornados |
| `date` | string | — | Data de referência em `YYYY-MM-DD` |
| `id` | string | `SLP` | Identificador da taxa referencial SELIC Pré |

Exemplo de payload:

```json
{"language":"pt-br","date":"2026-06-09","id":"SLP"}
```

### Resposta

Corpo de texto contendo um CSV em Base64. A aplicação:

1. decodifica o Base64 validando o conteúdo (entrada vazia → resultado vazio);
2. decodifica o CSV em `latin-1`;
3. divide as linhas com suporte a `\n` e `\r\n`, removendo espaços de cada campo;
4. ignora a primeira linha (cabeçalho) e linhas em branco;
5. interpreta as colunas separadas por `;` como
   `[descrição, day252, day360, rate]`;
6. rejeita linha malformada com erro de dados em vez de descartá-la em silêncio.

## Seleção de fonte por data

Implementada em `fetch_rates_for_date`
(`src/b3_selic_pre/infrastructure/b3_client.py`):

| Data solicitada | Fonte primária | Fallback |
| --- | --- | --- |
| Igual à data corrente (UTC) | `GetList` | — |
| Anterior à data corrente | `GetDownloadFile` | `GetList`, somente após esgotar os retries do CSV |

O fallback para `GetList` só ocorre quando o `GetDownloadFile` retorna vazio após
todas as tentativas. Erros de dados (CSV/JSON inválido, esquema inesperado) **não**
disparam troca de fonte: são propagados como erro.

A busca de evolução consulta 5 datas (hoje, 7, 14, 21 e 28 dias atrás) em paralelo
(5 workers). Falhas de comunicação por data são isoladas e a data fica sem registros,
sem interromper as demais.

Os Os controles de janela (`30 dias` a `Tudo`) e amostragem (`Semanal`, `Fibonacci`,
`Quinzenal`, `Mensal`, `Aleatório` e `Mediana`) da aba SELIC Pré leem o
repositório SQLite local (`b3_selic_rates`) com backfill lazy do cache bruto
válido e fallback para `rates/*.json`, em modo somente leitura: não consultam a
B3, não alteram o cache bruto e não mudam o fluxo de carga acima. A janela
`Tudo` inclui datas persistidas que já saíram da retenção bruta. Entradas
legadas v1 estruturalmente válidas para datas ausentes são migradas pelo
adaptador legado com origem explícita `LegacyCache`, normalização de literais e
preservação do arquivo; entradas legadas inválidas continuam miss, não são
importadas nem apagadas e permanecem disponíveis para auditoria.

## Retry e timeouts

- Timeout padrão por requisição: **60 s**.
- Resposta HTTP `200` com corpo vazio é tratada como falha transitória.
- Orçamentos independentes:
  - até **6 tentativas** quando o resultado permanece vazio;
  - até **3 tentativas** quando ocorre falha transiente de rede/transporte.
- Falhas transientes repetidas: `urllib.error.URLError`,
  `http.client.HTTPException`, `TimeoutError`, `ConnectionError`,
  `ssl.SSLError` e `socket.gaierror`.
- Backoff exponencial com jitter: tetos de `0.5`, `1.0`, `2.0`, `4.0` e `4.0` s,
  multiplicados por um fator aleatório em cada espera.
- Esgotados os orçamentos, é lançado `CommunicationError` identificando a data e a
  fonte.
- Para datas passadas, uma falha transiente do `GetDownloadFile` após os retries
  também aciona o fallback para `GetList`.
- JSON inválido, CSV inválido ou esquema inesperado **não** são repetidos.

## Classificação de erros

As exceções de rede/HTTP abaixo são tratadas como falha de comunicação e podem
gerar mensagem amigável na CLI e log em linha única:

- `urllib.error.URLError`
- `http.client.HTTPException`
- `TimeoutError`
- `ConnectionError`
- `ssl.SSLError`
- `socket.gaierror`

Erros de dados (`ValueError`/`TypeError`) representam resposta fora do contrato e
seguem o fluxo de erro da aplicação, sem retry.

## Fontes de mercado, reservas, M2 e feriados

- **Dólar:** BCB SGS 1 é a série oficial de referência; a B3 fornece câmbio
  oficial (`HistoricalExchange`) e futuros DOL (`HistoricalPrice`, normalizados
  de BRL por USD 1.000 para BRL/USD) como fonte complementar. O BCB Focus fornece
  medianas anuais para o cenário e os sinais de política cambial; o documento
  bruto `focus.json` evoluiu para v2 com `Data` (publicação), `Indicador` e as
  estatísticas (`Mediana`/`Minimo`/`Maximo`), mantendo leitura do v1 e a regra
  de última linha por ano sem ampliar a consulta HTTP.
- **Ouro:** o preço XAU/USD vem do contrato futuro `GC=F` do Yahoo Finance e é
  convertido para R$/g usando `XAU/USD × USD/BRL / 31,1034768`. Em falha de rede,
  o adaptador registra aviso e retorna série vazia, permitindo fallback para o
  último valor válido em cache; na leitura repository-first o ouro é derivado
  das observações persistidas de XAU/USD e USD/BRL, marcando `cache_defasado`
  pela idade do dado sem gravar observações derivadas.
- **Reservas internacionais:** BCB SGS 13621, conceito de liquidez, em US$
  milhões, com janela retida de três anos e indicadores determinísticos de
  direção.
- **M2:** BCB SGS 27810 como fonte primária e BCB SGS 27842 como fallback,
  armazenados em milhares de reais e apresentados em R$ trilhões. A série é
  mensal e usa janelas de 6 meses a 10 anos; as duas fontes são persistidas
  separadamente e o 27810 prevalece sobre o 27842 na mesma data.
- **Feriados:** página HTML anual da ANBIMA; o parser extrai feriados nacionais
  como categoria `ANBIMA` e injeta os recessos de 24/12 e 31/12 como categoria
  `B3`. Os anos, metadados, TTL, cache negativo e categorias ficam no SQLite
  (`holiday_years`, `holidays`, `idx_holidays_year`), com fallback para o cache
  persistido anterior. O JSON legado `calendar/holidays/{ano}.json` é importado
  de forma lazy e read-only (sem alterar os arquivos), inferindo os recessos B3
  conhecidos e ignorando arquivos inválidos; listagens e exportações informam a
  origem de cada item. O arquivo legado pode ser removido pelo housekeeping
  somente após migração verificada e TTL de graça de 30 dias.
- **Mercado, reservas e M2** compartilham o cache bruto por fonte/data em
  `$XDG_CACHE_HOME/b3-selic-pre/market/raw/`; o payload derivado de mercado é
  persistido no SQLite em `derived_payload_cache` (com equivalência e ganho de
  desempenho medidos em `persistence.md`), chaveado pelo estado normalizado do
  repositório (`market_import_state`), parâmetros de resolução/projeção e
  versão do esquema, validado por checksum e retido por três anos. O ouro em
  R$/g não gera mais arquivos `ouro_derivado`: é derivado na leitura de XAU/USD e
  USD/BRL persistidos, com fallback somente leitura ao artefato legado em bases
  não migradas. Reservas e M2 não usam artefatos derivados e são calculados a
  partir do repositório; frescor e início incremental consultam o SQLite primeiro
  quando a série está persistida, mantendo o snapshot bruto como
  aquisição/auditoria. As observações normalizadas e as expectativas Focus ficam
  no SQLite (`b3-selic-pre.db`) e são consultadas repository-first por GUI, CLI
  e MCP. O cache bruto fica como auditoria/fallback temporário por 30 dias
  pós-verificação (90 dias para M2 e snapshots mensais), removível apenas sob
  lock após hash e linhas conferirem; após expirar, o SQLite continua
  respondendo sem rede, sem esvaziar nem recriar arquivos brutos. A reconstrução
  lazy a partir do cache bruto não acessa a rede nem altera arquivos; o fallback
  legado é usado apenas quando não há dados persistidos aplicáveis. Derivados
  legados de reservas e M2 foram removidos do caminho normal. Falha de persistência é
  `PersistenceError`, distinta de `CommunicationError` e de erro de fonte,
  preserva o cache bruto e os dados anteriores e é reportada sem rebaixar o
  resultado da aquisição. Todos os clients usam timeout, retry transitório com
  backoff e erros de fonte explícitos.

- **Auditoria e housekeeping:** `b3-selic-pre auditoria-migracao` emite um
  relatório JSON somente leitura por domínio com contagens e motivos de
  importação, presença, pendência, conflito, invalidez, falha e verificação;
  `--backfill-verificacao` grava carimbos ausentes apenas quando o bruto
  corresponde aos dados persistidos, incluindo Tesouro. `b3-selic-pre
  limpeza-legado` simula e `--executar` remove sob lock apenas artefatos
  derivados allowlisted e verificados após o prazo de graça de 30 dias,
  preservando symlinks, corrompidos, modificados, desconhecidos e
  `rates/*.json`.

## Tesouro Transparente (CKAN)

### Descoberta

```text
GET https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=<dataset>
```

A resposta JSON deve ter `success: true` e um objeto `result`. O sistema não
interpreta HTML nem consome PDFs de metadados. Resposta inválida, `success`
falso, recurso ausente ou recurso ambíguo gera `TesouroDataError`.

Além do CKAN, a publicação **Balanço do Tesouro Direto (BTD)** é consultada na
página de publicações do Tesouro Transparente para localizar o XLSX mais recente
e complementar o estoque com meses posteriores ao CKAN, sem sobrescrever meses
já existentes.

### Datasets e recursos

| Grupo | Dataset | Recurso lógico | Nome no CKAN | CSV de cache | Colunas |
| --- | --- | --- | --- | --- | --- |
| vendas | `vendas-do-tesouro-direto` | `vendas` | Vendas do Tesouro Direto | `vendastesourodireto.csv` | 6, com `PU` |
| resgates | `resgates-do-tesouro-direto` | `recompra` | Recompras do Tesouro Direto | `recompras.csv` | 5, sem `PU` |
| resgates | `resgates-do-tesouro-direto` | `cupom` | Pagamento de Cupom de Juros do Tesouro Direto | `cupom.csv` | 6, com `PU` |
| resgates | `resgates-do-tesouro-direto` | `vencimento` | Vencimentos do Tesouro Direto | `vencimentos.csv` | 6, com `PU` |
| estoque | `estoque-do-tesouro-direto` | `estoque` | Estoque do Tesouro Direto | `estoque.csv` | 6, com `Mes Estoque` e `Valor Estoque` |

O dataset de vendas exige exatamente um recurso CSV. O dataset de estoque exige
um recurso CSV. O dataset de resgates é selecionado por nome/filename; quando há
dois recursos de cupom, vence o de maior `last_modified` (o mais novo é
superconjunto do antigo).

| Item | Valor |
| --- | --- |
| Separador | `;` |
| Datas | `DD/MM/YYYY` |
| Mês de estoque | `MM/YYYY` |
| Decimal | vírgula |
| Cabeçalho de vendas | `Tipo Titulo;Vencimento do Titulo;Data de Liquidacao da Venda;PU;Quantidade;Valor` |
| Cabeçalho de recompras | `Tipo Titulo;Vencimento do Titulo;Data Resgate;Quantidade;Valor` |
| Cabeçalho de cupom/vencimentos | `Tipo Titulo;Vencimento do Titulo;Data Resgate;PU;Quantidade;Valor` |
| Cabeçalho de estoque | `Tipo Titulo;Vencimento do Titulo;Mes Estoque;PU;Quantidade;Valor Estoque` |

### Download e cabeçalhos

O download usa `urllib.request`, em chunks de 64 KiB, timeout de 60 s e
cabeçalhos condicionais `If-None-Match` (`ETag`) e `If-Modified-Since`
(`Last-Modified`). O servidor pode responder `304 Not Modified`; nesse caso o
CSV não é regravado e apenas `checked_at` do metadata é atualizado.

Headers observados no spike:

```text
Content-Type: text/csv
Transfer-Encoding: chunked
Content-Range: bytes 0-7488602/7488603
ETag: "1792146545.96-7488603"
Last-Modified: Fri, 16 Oct 2026 10:29:05 GMT
```

O `Content-Range` é usado para validar o tamanho do corpo. `Content-Type` que não
começa por `text/csv`, corpo vazio ou corpo parcial é falha transitória; após os
retries, vira `CommunicationError`.

### Retry e classificação

- até 3 tentativas para rede, timeout, HTTP 429/5xx, corpo vazio/parcial e
  resposta não-CSV, com backoff exponencial e jitter;
- HTTP 4xx não transitório gera `CommunicationError` sem retry;
- CSV malformado, colunas ausentes, datas/valores inválidos e CSV vazio geram
  `TesouroDataError` e não são cacheados;
- a versão anterior do cache é preservada quando download ou parsing falham.

### Cache bruto e repositório SQLite

O cache bruto de aquisição permanece fora do banco e sujeito ao TTL de graça de
30 dias pós-importação verificada (CSV, metadados e cache normalizado do BTD):

```text
$XDG_CACHE_HOME/b3-selic-pre/tesouro/
├── vendastesourodireto.csv
├── metadata.json
├── recompras.csv
├── recompras.metadata.json
├── cupom.csv
├── cupom.metadata.json
├── vencimentos.csv
├── vencimentos.metadata.json
├── estoque.csv
├── estoque.metadata.json
└── estoque-btd.json      # cache normalizado do BTD, proveniência do XLSX
```

Cada recurso tem CSV e metadata independentes; a retenção de três anos do
conteúdo é feita no SQLite e os arquivos brutos seguem o TTL de graça de 30 dias
pós-importação verificada. O TTL de validade é aplicado por recurso: vendas e
recompras usam 1 hora quando o dado mais recente alcança o dia corrente ou o
último dia útil e 6 horas quando é histórico; cupom, vencimentos e estoque usam
24 horas. Cache ausente, vazio, corrompido, incompleto ou com `schema_version`
antigo é tratado como miss. A escrita do CSV/JSON e do metadata é atômica.
Falha em um recurso preserva a versão anterior e não impede os demais. O
housekeeping remove CSV/metadados/BTD somente sob lock e após `import_sha256`
compatível, linhas presentes no repositório e TTL vencido; arquivos alterados
ou com falha de importação são preservados.
O `estoque-btd.json` é o cache de aquisição/proveniência do BTD (não há XLSX
bruto persistido) e seus valores em reais são normalizados explicitamente para
centavos antes de ir ao SQLite.

Os dados normalizados consultados por CLI, MCP, clientes e sub-abas da GUI
ficam em `b3-selic-pre.db` (tabelas `treasury_*` e `source_metadata`), com
importação incremental por hash dos bytes brutos, validação integral antes da
transação, substituição atômica por origem e reconstrução a partir do cache
bruto sem rede quando o banco está vazio ou o hash diverge. Um `304` ou
conteúdo idêntico não dispara reimportação; falha de persistência preserva o
bruto e os dados anteriores. O refresh CLI/GUI continua serializado por lock
dedicado em `$XDG_CACHE_HOME/b3-selic-pre/tesouro/locks/analytics.lock`.

As séries analíticas `estoque`, `demanda` e `fluxo` são obtidas por consultas ao
repositório SQLite (`RepositoryTesouroSeriesProvider`), reutilizando taxonomia,
percentuais, fluxo líquido, buckets e janelas, com retenção de três anos
relativa ao `latest_data_date` e sem datas futuras. A sobreposição BTD consulta
`treasury_inventory` com `source='btd'` e acrescenta apenas meses posteriores ao
maior mês do CKAN. As janelas 14d/3m/12m/3a consultam os mesmos dados
normalizados, sem parse de CSV e sem rede; a invalidação é por hash da origem
(vendas afetam demanda/fluxo; recompra afeta fluxo; estoque/BTD afetam estoque).
O caminho padrão não grava nem lê snapshots JSON em `analytics/series/`; os
arquivos JSON de `$XDG_CACHE_HOME/b3-selic-pre/tesouro/analytics/` existentes
são legados ignorados e elegíveis ao housekeeping seguro (`limpeza-legado` com
verificação no SQLite e prazo de graça), sem afetar as séries. O backfill de
verificação também cobre o Tesouro: quando `import_sha256` de `source_metadata`
confere com o CSV/BTD e a origem tem linhas, o carimbo é registrado sem
reimportar nem alterar o bruto. Sem dados no repositório nem cache bruto,
a sub-aba orienta clicar em `Atualizar`.

### Semântica de valor e quantidade

A análise percentual do Tesouro Direto usa **valor** como base principal:

- composição do estoque: `Valor Estoque` do título/família dividido pelo total
  do mês consolidado;
- apetite do mercado: `Valor` das vendas do título/família dividido pelo total
  da janela (14 dias, 3 meses, 12 meses ou 3 anos).

`Valor Estoque` segue a metodologia do Tesouro (juros acumulados pela taxa de
emissão) e **não** representa preço de mercado nem valor de liquidação. O rótulo
da análise deve deixar essa ressalva explícita.

`Quantidade` é uma visão secundária, nunca a base do headline: o PU varia muito
entre produtos (por exemplo, `Tesouro Reserva` tem PU próximo de 10 contra cerca
de 1.000 dos demais), então a quantidade distorce a leitura de exposição e de
apetite. O fluxo líquido usa apenas vendas menos recompras antecipadas; cupons e
vencimentos são eventos contratuais e ficam fora do cálculo.

## Cache local

As respostas da B3 são cacheadas em disco e persistidas no repositório SQLite
local (ver `disk-cache` e `persistence.md`), não sendo uma fonte externa
adicional. O cache bruto `rates/*.json` permanece como auditoria e fallback, fora
do banco; a leitura consulta primeiro o repositório e só busca a B3 quando a
data não está localmente disponível (exceto `--no-cache`/`force`):

- data corrente respeita TTL configurável (padrão: 6 h / 360 min), usando
  `fetched_at`/`ttl_minutes` do repositório e do cache bruto;
- datas passadas não expiram;
- apenas resultados não vazios, completos e válidos na escala 2 são gravados no
  cache bruto e no SQLite, preservando o literal original da taxa;
- entradas vazias ou incompletas do schema corrente v2 são tratadas como miss e
  podem ser removidas/regravadas; entradas legadas v1 válidas são migradas pelo
  adaptador legado para datas ausentes com origem `LegacyCache`, sem sobrescrever
  datas existentes, e entradas legadas inválidas continuam miss e preservadas;
- entradas antigas com `ttl_minutes: 30` mantêm o TTL gravado e expiram uma
  última vez antes de serem regravadas com 360 min;
- o refresh forçado (`force=True`/`--no-cache`) ignora repositório e cache
  bruto e só atualiza ambos com curva completa e válida;
- o housekeeping importa as entradas v2 válidas e as legadas v1 elegíveis
  pendentes antes da limpeza sob o mesmo lock de taxas; entradas legadas
  inválidas são ignoradas e preservadas, os arquivos legados válidos não são
  removidos automaticamente (não há metadados que comprovem completude), a
  falha de importação registra aviso e mantém todos os brutos sem remoções, e os
  arquivos v2 recém-importados permanecem pelo TTL de graça configurável (30
  dias por padrão), preservando as curvas já persistidas no repositório após a
  expiração.

Os rótulos exibidos na GUI são `API B3` (`GetList`), `Arquivo oficial B3`
(`GetDownloadFile`) e `Histórico B3` (busca de evolução).

## Avaliação e riscos

- **Contrato não público**: os dois endpoints são internos do portal de
  derivativos da B3 e não possuem documentação pública, versionamento nem SLA.
  Mudanças de URL, esquema ou formato podem quebrar a aplicação.
- **Sem autenticação**: não há credenciais a proteger, mas também não há garantia
  de quota; a aplicação não conhece limites de rate limiting da B3.
- **Privacidade**: apenas data, idioma e identificador da taxa são enviados; não há
  dados pessoais, telemetria ou identificação do usuário.
- **Segurança de transporte**: todo tráfego usa HTTPS; a URL é montada a partir de
  constantes fixas, sem entrada do usuário no host ou esquema.
- **Dependência de rede**: indisponibilidade ou resposta vazia persistente resulta
  em falha de comunicação explícita, sem apresentar curva vazia como sucesso.
- **User-Agent**: as requisições usam o `User-Agent` padrão do `urllib` do Python.

## Manutenção

Arquivos relevantes:

| Arquivo | Responsabilidade |
| --- | --- |
| `domain/constants.py` | Base URL, `id`, idioma e defaults de paginação |
| `infrastructure/b3_list.py` | `GetList`, payload, paginação e completude |
| `infrastructure/b3_download.py` | `GetDownloadFile` e parsing do CSV |
| `infrastructure/b3_retry.py` | Retry de respostas vazias, falhas transientes e backoff |
| `infrastructure/b3_client.py` | Seleção de fonte, timeouts e busca histórica |
| `infrastructure/cached_client.py` | Leitura repository-first, cache em disco, TTL e rótulos de origem |
| `infrastructure/disk_cache.py` | Persistência e invalidação de entradas brutas |
| `infrastructure/rates_factory.py` | Composição dos serviços de taxas (banco lazy, repositório, ponte, cliente) |
| `infrastructure/persistence/rates_importer.py` | Backfill do cache bruto válido para o SQLite |
| `infrastructure/persistence/rates_bridge.py` | Ponte lazy por assinatura e lock dedicado de taxas |
| `infrastructure/tesouro_client.py` | Download condicional, retry e validação de corpo |
| `infrastructure/tesouro_discovery.py` | Descoberta CKAN e seleção de recursos |
| `infrastructure/tesouro_cache.py` | CSV e metadata por recurso, TTL e escrita atômica |
| `infrastructure/tesouro_cached_client.py` | Cliente de vendas, resgates e estoque com `force` |
