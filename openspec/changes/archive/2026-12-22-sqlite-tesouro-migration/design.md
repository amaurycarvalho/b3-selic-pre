# Design

## Context

A fundação `sqlite-persistence-foundation` foi concluída e arquivada:
`infrastructure/persistence/` concentra conexão, transações, migrações
(`DEFAULT_MIGRATIONS` ainda vazio), backup, codec decimal, segurança e
`PersistenceFactory`; `application/tesouro/ports.py` tem apenas a porta-stub
`TesouroRepository`; o domínio Tesouro ainda persiste CSVs brutos em
`$XDG_CACHE_HOME/b3-selic-pre/tesouro/` e snapshots analíticos JSON em
`analytics/series/`. Ver `proposal.md` para motivação e `specs/` para os
contratos.

Profiling read-only dos caches reais do Tesouro (data de referência 2026-12-22):

| Origem | Linhas | Tamanho | Escalas observadas | Identidade |
| --- | --- | --- | --- | --- |
| vendas | 102.988 | 7,60 MB | PU 6; quantidade/valor 2 | 110 chaves (título/vencimento/data) repetidas com valores distintos; 0 linhas idênticas |
| recompras | 105.100 | 6,57 MB | quantidade/valor 2 | 0 duplicadas; sem PU |
| cupom | 443 | 39,7 kB | PU 6; quantidade/valor 2 | 0 duplicadas |
| vencimentos | 103 | 8,1 kB | PU 6; quantidade/valor 2 | 0 duplicadas; valor até 11,3 bi |
| estoque CKAN | 9.193 | 722 kB | PU 6; quantidade/valor_estoque 2 | 0 duplicadas; meses 2002-01..2026-09 |
| estoque BTD | 1.773 | cache JSON 205 kB | valor_estoque com até 17 casas por ruído de ponto flutuante do XLSX | único por (título, mês); meses 2004-01..2026-10 |

Consequências imediatas do profiling que moldam o design:

- A fundação fixou escala 2 para `tesouro.*.pu`, mas os dados reais usam 6
  casas; o parser atual rejeita PU real e também rejeita vendas/recompras por
  `MAX_TESOURO_ROWS = 100_000` (vendas e recompras já superam 100 mil linhas).
  O ajuste de escalas e tetos é pré-requisito da importação.
- O BTD carrega ruído de ponto flutuante no `valor_estoque`; é necessário
  normalizar explicitamente para centavos antes de persistir.
- Os snapshots analíticos atuais têm 15.322 pontos (demanda), 906 (estoque) e
  7.858 (fluxo), com retenção de três anos e buckets diários/mensais.

## Goals / Non-Goals

**Goals:**
- Normalizar vendas, recompras, cupons, vencimentos, estoque CKAN e BTD em
  SQLite com identidade preservada e decimais exatos.
- Importação incremental idempotente por hash, transacional e recuperável a
  partir do cache bruto, mantendo os arquivos brutos intactos.
- Consultas e séries analíticas servidas pelo repositório, sem dual-write
  permanente de snapshots derivados e sem alterar regras financeiras, saídas da
  CLI/MCP/GUI ou a aquisição CKAN.
- Ajustar validação/escalas/tetos ao perfil real e manter guardas de
  arquitetura e limites de segurança da fundação.

**Non-Goals:**
- Remover fisicamente os caches/snapshots legados (fase 5) ou alterar a
  descoberta/download CKAN e BTD.
- Mudar taxonomia, fórmulas financeiras, janelas, buckets, rótulos ou formatos
  de saída.
- Migrar calendário, mercado, reservas ou SELIC Pré; adicionar dependências ou
  ORM; criar índices especulativos antes de medir consultas reais.

## Decisions

### D1. Schema normalizado e identidade
- Migration 1 append-only em `DEFAULT_MIGRATIONS` cria:
  - `source_metadata(source_key TEXT PRIMARY KEY, dataset_name, dataset_id, resource_id, resource_url, etag, last_modified, downloaded_at, checked_at, imported_at, size_bytes, row_count, first_data_date, last_data_date, content_sha256, import_sha256, reference_month, published_at, page_url, attachment_url, schema_version)`.
    `source_key` ∈ {`vendas`, `recompra`, `cupom`, `vencimento`, `estoque`,
    `estoque-btd`}. `import_sha256` é o hash dos bytes do arquivo de cache
    importado; `content_sha256` é o hash do documento original (XLSX/CSV).
  - `treasury_products(id INTEGER PRIMARY KEY, tipo_titulo TEXT NOT NULL,
    vencimento TEXT NOT NULL DEFAULT '', UNIQUE(tipo_titulo, vencimento))`.
    Vencimento vazio representa agregado do BTD (sem vencimento).
  - `treasury_sales(product_id FK, data_liquidacao, pu_e6, quantidade_e2,
    valor_e2, occurrence INTEGER NOT NULL DEFAULT 0, UNIQUE(product_id,
    data_liquidacao, pu_e6, quantidade_e2, valor_e2, occurrence))`.
  - `treasury_redemptions` (recompra): `product_id`, `data_resgate`,
    `quantidade_e2`, `valor_e2`, `occurrence`, com unicidade equivalente e sem
    PU.
  - `treasury_coupons` e `treasury_maturities`: `product_id`, `data_resgate`,
    `pu_e6`, `quantidade_e2`, `valor_e2`, `occurrence`, com unicidade própria.
  - `treasury_inventory(product_id FK, source TEXT CHECK(source IN
    ('ckan','btd')), mes, pu_e6 NULL, quantidade_e2 NULL, valor_estoque_e2,
    occurrence, UNIQUE(source, product_id, mes, occurrence))`.
- Escalas explícitas no nome da coluna (`_e6` = 6 casas, `_e2` = 2 casas)
  evitam ambiguidade com o codec. `INTEGER` escalado exato; sem `REAL`.
- `occurrence` preserva linhas idênticas da origem sem violar a unicidade;
  chaves repetidas com valores distintos já são distinguidas pelos demais
  campos da chave. A reimportação substitui a origem inteira, portanto não
  acumula ocorrências entre execuções.
- Índices mínimos nas colunas de data/mês e `(source, mes)` para as consultas
  por janela; índices adicionais somente após medição na fase 5.
- Alternativa rejeitada: uma única tabela genérica de fatos com `tipo_resgate`
  (menos clara e contraria as tabelas nomeadas na proposta); chave surrogate
  sem identidade natural (permitiria duplicação em reimportação).

### D2. Escalas, arredondamento e limites baseados no profiling
- Atualizar `FIELD_SCALE_REGISTRY`: `tesouro.venda.pu`,
  `tesouro.resgate.pu` e `tesouro.estoque.pu` passam a 6; quantidade/valor/
  valor_estoque permanecem 2; adicionar `tesouro.estoque_btd.valor_estoque`
  com 2.
- `application/tesouro/_decimal.py` passa a receber a escala esperada por campo
  (PU 6; demais 2), mantendo rejeição de não finitos, escala excedente,
  overflow int64 e tamanho. A validação continua antes de qualquer gravação.
- BTD: `parse_btd_xlsx`/`_million` normaliza o valor em reais com
  arredondamento explícito para centavos (`quantize_explicit` com
  `ROUND_HALF_UP`), documentado como normalização monetária do ruído de ponto
  flutuante do XLSX, em vez de arredondamento implícito no codec.
- Elevar tetos com folga sobre o perfil real e documentá-los em
  `docs/misc/persistence.md`: `MAX_TESOURO_ROWS = 250_000` e
  `MAX_TESOURO_PAYLOAD_BYTES = 25_000_000` (vendas ~7,6 MB/103 mil linhas;
  recompras ~6,6 MB/105 mil linhas; headroom > 2x). Os testes existentes que
  sobrescrevem as constantes continuam válidos.
- Alternativa rejeitada: manter `TEXT` para PU (perde ordenação/índices
  numéricos em SQL); manter escala 2 (rejeita dados reais); usar `REAL` para
  BTD (inexato e proibido para financeiro).

### D3. Importação transacional por origem
- O fluxo de importação lê o arquivo bruto do cache (CSV CKAN ou JSON
  normalizado do BTD), calcula `import_sha256` dos bytes e valida/parseia
  integralmente antes de abrir transação.
- No repositório, uma única transação curta (`BEGIN IMMEDIATE`) por origem:
  1. se `source_metadata.import_sha256` coincide e há linhas da origem, não faz
     nada (idempotente);
  2. exceção: apaga as linhas de operação daquela origem (tabela
     correspondente; para `estoque`/`estoque-btd`, `DELETE` por `source`);
  3. faz upsert dos produtos por `(tipo_titulo, vencimento)` e insere as
     linhas com `occurrence` calculada na ordem de origem;
  4. atualiza `source_metadata`.
- Qualquer falha reverte a transação: dados anteriores permanecem. Validação
  falha antes da transação e não toca o banco. O arquivo bruto nunca é
  apagado/reescrito pela importação.
- Concorrência segue a ordem da fundação: `ActionLock` de aquisição →
  transação curta de importação → liberar; leitores usam WAL. Repositório usa
  SQL estático em constantes; sem construção dinâmica de SQL fora de migrations.
- Rebuild a partir do bruto: se `source_metadata` está ausente ou o hash em
  cache diverge, a leitura chama a mesma rotina de importação (sem rede) antes
  de consultar; se não há cache bruto, a origem é tratada como ausente.

### D4. Porta de repositório e integração da aplicação
- Expandir `application/tesouro/ports.py` com DTOs e `TesouroRepository`:
  substituição atômica por origem (`replace_sales`, `replace_redemptions`,
  `replace_coupons`, `replace_maturities`, `replace_inventory_ckan`,
  `replace_inventory_btd`), leitura de metadados, consultas filtradas de
  vendas/resgates/estoque (incluindo BTD) e indicadores de disponibilidade.
  `application` não conhece SQL nem `sqlite3`.
- Implementar `SqliteTesouroRepository(SqliteRepository)` em
  `infrastructure/persistence/repositories/tesouro_repository.py`, com SQL
  estático e parâmetros para valores; agregações financeiras usam `SUM` sobre
  inteiros escalados e conversão/divisão `Decimal` na aplicação (sem `AVG`).
- Adicionar fábrica de serviços do Tesouro (`build_tesouro_services`, no padrão
  das fábricas de calendário/mercado) que monta cliente, cliente BTD, repositório
  e provider de séries, aceitando `repository=` injetado. `presentation/cli.py`
  e `presentation/gui/launch.py` passam a usá-la; MCP continua recebendo o
  cliente/serviços montados.
- `TesouroDiretoClient` mantém as assinaturas públicas de `fetch_*` e
  `read_cached_*`: após baixar/validar/gravar o bruto, importa no repositório;
  em leitura de cache, consulta o repositório se atualizado, senão importa do
  bruto. O cliente BTD faz o mesmo com o cache normalizado JSON e persiste em
  `treasury_inventory` com `source='btd'`.
- Alternativa rejeitada: fazer a apresentação abrir SQL direto (viola camadas e
  guardas de arquitetura); duplicar lógica de fetch/parse por comando.

### D5. Sobreposição BTD e estoque
- Estoque CKAN e BTD ficam em `treasury_inventory` com discriminador `source`.
- A consulta reconstrói `EstoqueTesouroDireto`/`EstoqueMensalTitulo` e aplica
  a regra existente `merge_estoque`: BTD só acrescenta meses estritamente
  posteriores ao maior mês do CKAN; meses coincidentes mantêm o CKAN; nenhum
  registro duplicado.
- Falha de atualização/importação do BTD mantém os registros anteriores (não há
  commit) e não bloqueia o estoque CKAN; o status/aviso atual permanece.
- O JSON normalizado do BTD continua sendo o cache de aquisição/proveniência
  (não há XLSX bruto persistido), agora importado para o repositório; os dados
  normalizados consultados vêm do SQLite.

### D6. Séries analíticas e equivalência
- As séries `estoque`, `demanda` e `fluxo` passam a ser produzidas por um
  provider/serviço headless alimentado pelo repositório, reutilizando as
  funções puras de taxonomia, percentual, fluxo líquido, buckets e janelas.
  `CachedTesouroSeriesProvider`/`TesouroSeriesSnapshot` permanecem como
  referência de contrato/testes de equivalência, mas a composição padrão não
  grava novos snapshots JSON (sem dual-write).
- Retenção de três anos é aplicada na consulta/série relativa ao
  `latest_data_date`; as linhas normalizadas completas permanecem no banco para
  auditoria/reprocessamento (fase 5 decide poda/limpeza).
- Invalidação: hash de `vendas` afeta demanda/fluxo; `recompras` afeta fluxo;
  `estoque` e `estoque-btd` afetam estoque. Somente a origem alterada é
  reimportada.
- Equivalência: testes comparam builders legados e snapshots JSON existentes
  contra as consultas SQL para os mesmos dados; demanda/fluxo e estoque CKAN
  exatos; meses BTD dentro de tolerância documentada (≤ 0,01 ponto percentual)
  devido à normalização para centavos.
- O pré-cálculo da GUI vira a etapa de importação/atualização do repositório
  após refresh, mantendo-se fora da thread da UI, não bloqueante e sem disparo
  em `304`/conteúdo idêntico. Sem dados no repositório nem cache bruto, o estado
  vazio/orientação de `Atualizar` permanece.

### D7. Erros, atomicidade e observabilidade
- `CommunicationError` continua para rede/HTTP; `TesouroDataError` para
  schema/valores; falhas de escrita/leitura SQLite são `PersistenceError` (e
  subclasses), nunca reclassificadas como comunicação nem fonte.
- Falha de persistência após aquisição bem-sucedida preserva o bruto e os dados
  anteriores; a UI/CLI reporta o erro de persistência.
- Diagnóstico existente (`diagnostico`) e limites da fundação são preservados;
  a migration 1 é aditiva e não destrutiva.

### D8. Documentação
- `docs/misc/persistence.md`: schema, escalas revisadas, limites revisados,
  identidade/ocorrência, importação incremental/rebuild, BTD e mapeamento das
  séries analíticas.
- `docs/misc/datasources.md`: deixar explícito o que permanece em CSV/JSON de
  aquisição e o que é consultado no SQLite, incluindo BTD e snapshots legados.

## Risks / Trade-offs

- [Alterar escala de PU de 2 para 6 e tetos de parser afeta testes/contratos da
  fundação] → atualizar registro de escalas, testes de codec/validação e
  documentação na mesma change, com verificação de regressão completa.
- [Arredondar BTD para centavos altera levemente percentuais do mês BTD] →
  arredondamento explícito e documentado; equivalência com tolerância para BTD
  e exatidão para as demais séries.
- [Substituição por origem com tabelas compartilhadas (`treasury_products`)]
  → não apagar produtos ao substituir origem; apenas linhas da origem e
  `source_metadata`; transação única evita estado parcial.
- [Duplicatas idênticas e ocorrência] → identidade com `occurrence` calculada
  deterministicamente na ordem da origem; reimportação substitui a origem, sem
  acúmulo.
- [Reimportar/consultar 100+ mil linhas a cada abertura] → só reimporta quando
  hash muda; consultas filtram por data/mês e usam índices mínimos; tempo será
  medido na fase de consolidação.
- [Guardas de arquitetura proíbem SQL dinâmico na persistência] → usar
  constantes SQL estáticas e parâmetros; variações de ordenação/filtro são
  resolvidas por instruções estáticas distintas, nunca por interpolação.
- [Falha de leitura do repositório durante exibição] → manter separação de
  erros e estados de falha atuais; não apagar cache bruto.

## Migration Plan

1. Ajustar escalas, parser/tetos e normalização BTD; atualizar testes e docs.
2. Adicionar migration 1 e o repositório SQLite com importação atômica,
   identidade/ocorrência, metadados e consultas.
3. Implementar rebuild a partir do cache bruto e integrar clientes BTD/CKAN e
   fábrica/composition roots, mantendo as APIs e saídas atuais.
4. Migrar as séries analíticas para consultas ao repositório e substituir o
   caminho de snapshots JSON na GUI; adicionar testes de equivalência.
5. Validar falhas/atomicidade/concorrência, limites/escalas com dados reais,
   guardas de arquitetura, documentação e suíte completa.

Rollback: a migration é aditiva; remover a wiring/fábrica e voltar o caminho de
leitura para os caches/snapshots legados (ainda preservados) mantém a
aplicação funcional. Os dados no SQLite podem ser descartados/recriados a
partir dos arquivos brutos; nenhuma migração destrutiva é executada.
