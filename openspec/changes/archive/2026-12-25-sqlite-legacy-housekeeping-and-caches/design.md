# Design

## Context

Ver `proposal.md` para a motivação. A auditoria foi feita sem alterar o banco
local nem o cache: conexão SQLite somente leitura em
`~/.local/share/b3-selic-pre/database/b3-selic-pre.db` e inspeção dos arquivos
em `~/.cache/b3-selic-pre/`.

### Estado local encontrado

O banco está em `user_version = 4`, `journal_mode = wal`, `integrity_check = ok`
e contém os dados normalizados dos domínios já consolidados:

| Domínio | Dados no SQLite | Observação |
| --- | --- | --- |
| Tesouro | 102.988 vendas, 105.100 recompras, 443 cupons, 103 vencimentos, 173 produtos, 11.025 estoque (9.252 CKAN + 1.773 BTD) | `source_metadata` tem os 6 recursos e os hashes dos arquivos brutos conferem |
| Mercado/Focus | 1.893 observações: 311 `usd_brl`, 541 `xau_usd`, 756 `reserves_usd`, 143 + 142 M2; 15 expectativas Focus | `market_import_state` tem 6 fontes; `ouro_derivado` é derivado e não persistido |
| SELIC Pré | 17.600 registros em 63 datas (2026-09-21 a 2026-12-23) | 63 arquivos v2 completos; existem 64 arquivos legados adicionais fora do banco |
| Calendário | 1 ano (`2026`) e 15 feriados | JSON legado ainda presente e verificado, dentro do TTL de graça |

`raw_cache_state` tem 920 carimbos: 852 de mercado (`bcb_sgs_1` 311 +
`yahoo_gc_f` 541), 63 de taxas, 1 de calendário, 1 de Focus, 2 de M2 e 1 de
reservas. Não há nenhum carimbo do domínio Tesouro, embora os seis arquivos
brutos existam e seus hashes coincidam com `source_metadata`.

### Motivos das lacunas locais

1. **Taxas legadas (64 datas):** `is_valid_entry` exige `schema_version = 2`,
   `complete = true` e `expected_count`; os 64 arquivos têm apenas `cached_at`,
   `ttl_minutes` e `records` (3 também têm `version = 2`). Por isso
   `RateHistoryImporter` os rejeita. Todos os 64 passam pela validação
   estrutural de curva quando a origem é aceita, mas não têm metadados que
   comprovem completude. Há ainda `rate` com espaços/CR de versões antigas que a
   validação normaliza ao persistir. O `DiskCache.get` fora do modo read-only
   pode apagar uma entrada legada ao tratá-la como miss, o que contraria a
   preservação segura.
2. **`ouro_derivado` (314 arquivos):** é uma série derivada antiga, ignorada pelo
   importador e sem carimbo de verificação. O refresh de mercado ainda grava
   esses arquivos e o payload de mercado usa sua assinatura no cálculo da chave
   do pré-cálculo. Os dados de entrada (`usd_brl` e `xau_usd`) já estão no
   SQLite e permitem derivar a série na leitura.
3. **Tesouro sem carimbos de verificação:** os dados e hashes estão migrados,
   mas os arquivos brutos não receberam `raw_cache_state`. Em uma leitura em que
   o hash do arquivo já coincide com o repositório, a ponte não reimporta nem
   registra o carimbo; sem backfill, o housekeeping não consegue iniciar o TTL
   de graça desses arquivos.
4. **Artefatos derivados/pré-calculados legados:** existem `market/derived`
   (39 diretórios), `market/precomputed` (39 artefatos, sendo o atual usado),
   `market/reservas/precomputed` (27), `market/m2/precomputed` (1),
   `tesouro/analytics/series` (3 séries) e `tesouro/analytics/manifest.json`.
   Reservas, M2 e Tesouro não leem mais esses diretórios; o mercado ainda lê o
   arquivo de `market/precomputed`, com chave dependente do cache bruto.
5. **Histórico de falha já corrigido:** o log de 2026-12-22 registra falha de
   normalização do BTD (`44846463.280000002000000`); a importação posterior
   normalizou os valores e persistiu 1.773 linhas. Esse caso deve permanecer
   coberto por teste de regressão e aparecer no relatório de migração se voltar
   a ocorrer.

### Inventário de aceleração dos gráficos

| Aba/sub-aba | Fonte dos dados | Cache derivado persistido | Decisão |
| --- | --- | --- | --- |
| SELIC Pré e Evolução | `b3_selic_rates` | Nenhum; cálculo sob demanda (≈13,9 ms no benchmark) | Manter sob demanda |
| Tesouro (estoque, apetite, visão geral) | `treasury_*` + `source_metadata` | Snapshots em memória por provider, invalidados por hash; sem persistência derivada (≈1–7 ms) | Manter sob demanda |
| Câmbio e Ouro (Dólar e Ouro) | `market_observations` + `focus_expectations` | `market/precomputed/<hash>/artifact.json` em arquivo, chaveada por assinatura dos arquivos brutos (≈10 ms versus ≈1,25 s repository-only) | Migrar para SQLite e chavear pelo estado do repositório |
| Reservas Internacionais | `market_observations` | Nenhum; payload do repositório (≈25 ms); artefatos legados ignorados | Manter sob demanda |
| Monetário (M2) | `market_observations` | Nenhum; payload do repositório (≈12,5 ms); artefatos legados ignorados | Manter sob demanda |
| Feriados | `holidays`/`holiday_years` | Nenhum; consulta pequena | Manter sob demanda |

A chave atual do pré-cálculo de mercado foi conferida contra o manifesto local:
o artefato atual é encontrado enquanto os arquivos brutos existem. Simulando a
ausência do cache bruto, a chave muda e o artefato deixa de ser encontrado,
confirmando o acoplamento ao cache bruto. Como o SQLite passa a ser a fonte
durável, essa dependência precisa ser removida.

## Goals / Non-Goals

**Goals:**
- Explicar e migrar dados legados de forma auditável, idempotente e reversível.
- Separar migração/fallback legado do caminho normal de leitura/gravação.
- Manter o cache bruto como buffer de aquisição, auditoria e recuperação, sem
  acoplá-lo à aceleração de gráficos.
- Persistir no SQLite o único cache derivado com ganho comprovado (payload de
  mercado) e manter os demais cálculos sob demanda por serem rápidos.
- Deixar os testes alinhados a TRIMS e remover cobertura de código morto.

**Non-Goals:**
- Criar cache derivado persistido para Tesouro, Reservas, M2, SELIC, Evolução
  ou Feriados sem evidência de regressão relevante.
- Remover o cache bruto de aquisição ou migrar automaticamente dados de fontes
  externas para novos formatos de rede.
- Alterar formatos de payload/gráficos, regras financeiras ou interfaces de
  usuário.
- Apagar automaticamente arquivos legados de taxas cuja completude não possa
  ser comprovada.

## Decisions

### 1. Classificar o cache bruto em três papéis explícitos

- **Aquisição/auditoria:** novos downloads continuam gravando o bruto validado
  antes da importação transacional para o SQLite, preservando a recuperação em
  falha de persistência. O TTL de graça continua removendo apenas brutos
  verificados e vencidos.
- **Migração legada:** leitores/importadores de formatos antigos ficam isolados
  e são acionados somente para chaves ausentes ou não verificadas; não são
  usados como caminho normal de apresentação quando o SQLite já contém a data.
- **Fallback temporário:** leituras repository-first podem consultar o bruto
  válido quando o repositório ainda não tem a data (base ainda não migrada),
  sempre em modo somente leitura.

Assim, a remoção de rotinas antigas não quebra máquinas que ainda têm somente
cache legado; o que sai do caminho normal são as rotinas mortas e as leituras
que ignoravam o SQLite.

### 2. Auditoria durável e hardening da migração

Adicionar uma tabela de auditoria de migração (por exemplo,
`cache_migration_audit`) com domínio, chave, status
(`imported`, `already_present`, `conflict`, `preserved_invalid`, `failed`),
motivo, hash do arquivo, contagem de linhas e instante. O relatório combina uma
leitura do estado do SQLite com a varredura do cache, sem mutação, e
deve distinguir dados normalizados, brutos pendentes, legados ignorados e
artefatos derivados.

A importação seguirá um pipeline de pré-validação fora da transação, verificação
de conflito com o SQLite e escrita atômica; a verificação só é registrada após
confirmar que os registros persistidos correspondem à entrada validada. Falhas
preservam o arquivo e o banco. Um backfill idempotente registra carimbos para
dados já persistidos quando o hash do bruto confere, corrigindo o caso do
Tesouro sem reimportar. `DiskCache` e os bridges deixam de apagar entradas
legadas em leitura normal.

### 3. Adaptador legado para taxas v1

Criar um caminho de migração separado que reconheça a forma v1
(`cached_at`, `ttl_minutes`, `records`, opcionalmente `version`), valide os
mesmos invariantes estruturais da curva v2 e importe somente datas ausentes.
A origem fica registrada como `LegacyCache` (valor adicionado por migração
append-only/não destrutiva, com reconstrução transacional da tabela de taxas e
conferência de linhas), sem inferir `GetList` ou `GetDownloadFile`. O arquivo
legado permanece no disco; a remoção automática não é permitida porque não há
`expected_count`/`complete` para comprovar a completude original. Datas já
existentes são conflitos reportados e nunca sobrescritos.

### 4. Cache derivado de mercado no SQLite

Substituir o artefato/manifesto em arquivo por uma tabela
`derived_payload_cache` (ou equivalente) com chave composta
`(cache_kind, cache_key)`, `schema_version`, assinatura normalizada das fontes,
`latest_data_date`, `generated_at`, `payload_json` e checksum SHA-256. A chave
do payload de mercado combina:

- `market_import_state.content_hash` e `last_reference_date` das fontes
  normalizadas aplicáveis (`bcb_sgs_1`, `yahoo_gc_f`, `bcb_focus`; `dol_front` e
  `b3_bdi` quando presentes);
- parâmetros de resolução/projeção do `MarketConfig`;
- versão do esquema.

`ouro_derivado` sai da chave e da escrita: o ouro é derivado de `xau_usd` e
`usd_brl` do repositório. A leitura valida estrutura/checksum; payload inválido
é miss e recalcula sob demanda. A retenção segue a janela de três anos baseada
em `latest_data_date`, com remoção sob lock/transação. A tabela não é um novo
barramento de SQL livre: fica na infraestrutura de persistência, atrás de porta
injetável, e não recebe payload de `application` diretamente.

Alternativa descartada: manter o arquivo e apenas trocar a chave para SQLite.
Elimina parte do acoplamento, mas mantém duas formas de persistência e não
atende ao objetivo de registrar o cache justificado no banco. Alternativa
descartada para as outras abas: persistir snapshots derivados de Tesouro,
Reservas, M2 e SELIC; o benchmark atual mostra cargas de milissegundos e a
duplicação aumentaria risco de inconsistência sem ganho relevante.

### 5. Retirada segura de rotinas e artefatos legados

- Remover do caminho normal: `HolidayCache` e `calendar/housekeeping.py`
  (substituídos por `SqliteHolidayRepository`), `reserves/housekeeping.py`,
  `m2/housekeeping.py` (sem uso de produção), escrita de `ouro_derivado` no
  refresh, leitura/escrita de `derived/` e dos namespaces legados de
  pré-cálculo de reservas/M2, e a implementação em arquivo de
  `MarketPrecomputeCache` após a migração para SQLite.
- Manter somente compatibilidade legada necessária: importadores de JSON legado
  de calendário e taxas, leitura somente leitura de `ouro_derivado` para bases
  ainda não migradas e fallback de cache bruto para o repositório ausente.
- Ajustar reservas/M2 para consultar frescor/início incremental repository-first
  quando o SQLite contiver a série; snapshots brutos continuam como saída de
  aquisição/auditoria, não como estado principal.
- Housekeeping de artefatos legados: allowlist explícita, lock do domínio,
  dry-run/relatório, verificação de presença normalizada no SQLite, preservação
  de symlinks/desconhecidos/corrompidos/modificados e remoção somente após o
  prazo de graça. `rates/*.json` legados ficam fora da remoção automática.

### 6. TRIMS nos testes

Registrar TRIMS em `test-suite-performance` e aplicar na limpeza da suíte:
remover imports órfãos de `HolidayCache`/housekeepings antigos, substituir
testes do cache de arquivo de mercado por testes da tabela SQLite, trocar o
teste que valida exclusão de legado por preservação/migração, atualizar testes
de importação de taxas para o adaptador legado e isolar testes de migração
legada com marcador próprio (por exemplo `legacy_migration`) para revisão
periódica. Testes de UI continuam no orçamento atual e não são adicionados.

## Risks / Trade-offs

- **Completude de taxa v1 não é demonstrável** → importar apenas após validação
  estrutural, registrar origem `LegacyCache`, manter o arquivo e reportar no
  audit; nunca apagar automaticamente. O risco residual de uma curva antiga
  truncada fica explícito, em vez de ser mascarado como dado v2.
- **Reconstrução da tabela de taxas na migração 5** → executar em transação
  única, copiar todas as linhas, conferir contagem/hashes antes/depois e testar
  rollback; manter backup SQLite e os brutos intactos.
- **Mudança de chave do cache de mercado** → haverá um miss inicial e um
  recálculo do payload após a atualização; isso é aceitável e medida de
  regressão deve confirmar o retorno ao ganho de ≈10 ms. Payload antigo não é
  reutilizado com chave nova.
- **Remoção de caminhos legados pode afetar bases antigas** → manter adapters de
  migração e fallback somente leitura até que o banco local esteja normalizado;
  nunca remover arquivos antes de verificação e TTL.
- **Limpeza de testes pode reduzir cobertura** → preservar testes de contrato de
  migração e executar suíte completa, lint e complexidade; remover somente testes
  de código morto ou duplicações comprovadas.
- **Cache em SQLite aumenta o banco** → payload de mercado é pequeno (~dezenas
  de KB), com retenção de três anos e validação de checksum; o custo é muito
  menor que o ganho de evitação de ≈1,2 s por carga.

## Migration Plan

1. **Schema e auditoria:** publicar migração 5 com auditoria de migração,
   tabela de payload derivado e suporte à origem `LegacyCache` (reconstrução
   transacional de `b3_selic_rates`), com testes de rollback e integridade.
2. **Hardening e legado de taxas:** adicionar adaptador v1 e relatório de
   auditoria; impedir exclusão de legado em leitura normal; backfill de
   carimbos de verificação existentes (incluindo Tesouro); validar no banco
   local que as 64 datas legadas entram sem alterar os arquivos.
3. **Cache de mercado:** migrar payload pré-calculado para SQLite com chave pelo
   estado do repositório; remover escrita de `ouro_derivado` e dependência de
   assinatura de arquivos brutos; ajustar refresco de reservas/M2 para estado
   repository-first.
4. **Limpeza de legado:** remover classes/housekeepings mortos e caminhos de
   artefatos legados; executar primeiro o relatório/dry-run do housekeeping de
   artefatos legados locais e só depois a limpeza sob lock/TTL; preservar os
   arquivos de taxas legados.
5. **Testes e documentação:** aplicar TRIMS, remover/substituir testes órfãos,
   adicionar marcador de migração legada, atualizar `docs/misc/persistence.md` e
   `docs/misc/datasources.md` com o inventário e as decisões.
6. **Rollback:** as tabelas novas são aditivas e o cache derivado pode ser
   descartado/recalculado; o banco pode ser restaurado de backup e os brutos
   preservados permitem reconstrução. Nenhuma remoção de artefato legado ocorre
   sem verificação prévia.
