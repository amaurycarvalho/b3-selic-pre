# Design

## Context

Ver `proposal.md` para a motivação. O estado atual relevante:

- `DiskCache.housekeeping()` chama `disk_cache_retention.housekeeping()`, que sob
  `action_lock` apenas remove arquivos `rates/*.json` já verificados em
  `raw_cache_state` e expirados pelo TTL de graça.
- O cliente de taxas chama housekeeping após gravações bem-sucedidas
  (`fetch_reference_rates`, `fetch_rates_download`, `fetch_rates_for_date`) e ao
  final de `fetch_historical_rates`.
- `RateHistoryBridge.note_write()` marca `self._signature` com a assinatura do
  diretório `rates/` inteiro após persistir uma única curva. Em um processo cuja
  primeira ação é um `force=True`, o `ensure_ready()` não roda antes e a
  assinatura envenenada impede backfill posterior no mesmo processo.
- `RateHistoryImporter.import_all()` já é idempotente e seletivo: valida cada
  arquivo com `load_entry()`, ignora legado/inválido sem tocar no arquivo,
  reutiliza a verificação existente quando hash e curva conferem e preserva o
  primeiro `verified_at` em `raw_cache_state`.

## Goals / Non-Goals

**Goals:**

- Garantir que o housekeeping de taxas, ao rodar, importe sob o lock existente as
  entradas v2 válidas ainda ausentes antes de remover qualquer bruto.
- Preservar brutos e abortar a limpeza quando a importação falhar.
- Eliminar a assinatura global envenenada após `note_write()` sem introduzir
  reimportações desnecessárias a cada chamada de housekeeping.
- Cobrir o cenário real de repositório parcial e escrita seguida de leitura.

**Non-Goals:**

- Migrar ou normalizar as entradas legadas sem `schema_version`/`complete`.
- Alterar schema SQLite, TTL de 30 dias, regras de validação financeira ou HTML.
- Fazer leituras somente-cache do MCP escreverem ou removerem arquivos brutos.
- Mudar o comportamento do housekeeping de outros domínios (mercado, Tesouro,
  calendário).

## Decisions

### 1. Backfill dentro do housekeeping, antes da limpeza, compartilhando o lock

`disk_cache_retention.housekeeping()` passa a aceitar uma integração opcional de
sincronização (bridge de taxas ou importer) e, dentro do mesmo `action_lock` já
usado pela limpeza:

1. Se o repositório implementa o contrato de histórico (`replace_curve`),
   sincroniza o cache bruto válido para o SQLite.
2. Só depois itera os arquivos datados para o `cleanup_file()` por TTL.
3. Se a sincronização levantar erro de persistência/validação, registra aviso e
   retorna sem remover nenhum arquivo.

O `RateHistoryImporter` é chamado diretamente; não se chama
`RateHistoryBridge.import_all()`, que adquire o mesmo lock e causaria lock
aninhado. Repositórios que não expõem `replace_curve` (fakes de teste ou usos
históricos) mantêm apenas a limpeza dos já verificados.

Alternativa considerada: rodar o backfill apenas no cliente antes de chamar
housekeeping. Foi descartada porque deixaria qualquer outro chamador de
`DiskCache.housekeeping()` (presente ou futuro) sem a garantia.

### 2. Sincronização incremental via assinatura do bridge

Para não repetir validação/hash de todos os arquivos a cada fetch, o bridge de
taxas expõe uma sincronização que assume o lock já adquirido (por exemplo
`sync_locked()`), reutilizada por `ensure_ready()` e pelo housekeeping:

- Compara a assinatura atual do diretório com `self._signature` (com cache por
  `directory_stamp`, como já existe).
- Se não mudou, retorna sem importar.
- Se mudou, executa `importer.import_all()` e atualiza `self._signature`.

O `CachedB3Client` passa seu `bridge` ao chamar `DiskCache.housekeeping()`. Se o
housekeeping for chamado diretamente com um repositório que tenha `replace_curve`
e sem bridge, cria um `RateHistoryImporter` pontual. Quando o lock não for
fornecido nesse caso, deriva o mesmo caminho padrão do bridge
(`.<cache-name>-rates.lock`) para evitar importação concorrente sem proteção.

Alternativa considerada: chamar `importer.import_all()` sempre. Foi descartada
como padrão por revalidar hash/conexões em cada fetch; o bridge com assinatura
mantém o custo amortizado e o importer continua sendo a fonte de validação.

### 3. `note_write()` invalida a assinatura em vez de marcar tudo como sincronizado

Após persistir uma curva, `_persist_curve()` continua registrando a verificação
daquele arquivo, mas `note_write()` deixa de setar
`_signature = _current_signature()`. Em vez disso, limpa `self._signature` (por
exemplo `self._signature = None`), forçando a próxima sincronização/leitura a
comparar o estado real do diretório e importar eventuais pendências.

Alternativa considerada: manter assinatura por data. É mais preciso, porém
adiciona estado por arquivo ao bridge; a invalidação global é simples, o
`import_all()` existente já evita reescrita de entradas verificadas e a
assinatura por diretório só é recalculada quando algo muda.

### 4. Registro de verificação preservado

`RawRetentionStore.record_file()` já preserva `verified_at` quando o hash não
mudou. Entradas já verificadas continuam com o TTL original; entradas novas
importadas pelo housekeeping recebem `verified_at` do momento da importação e
não podem ser removidas na mesma execução, pois a limpeza vem depois do backfill
e exige TTL vencido.

## Risks / Trade-offs

- **Custo de sincronização após cada gravação** → assinatura do bridge evita
  trabalho quando o diretório não mudou; medir com o cache real (62+ arquivos) e,
  se necessário, otimizar a checagem de verificadas sem alterar a política de
  verificação por hash.
- **Deadlock de lock** → sincronização chamada apenas em variante que assume o
  lock do housekeeping; `ensure_ready()` mantém a aquisição própria e chama a
  mesma variante interna.
- **Falha de banco durante housekeeping** → capturar erro, registrar log e não
  remover brutos; falha não deve rebaixar a resposta de aquisição já concluída.
- **Housekeeping passar a escrever no SQLite** → é o mesmo backfill lazy já
  permitido nos fluxos de leitura de repositório; MCP somente leitura não chama
  housekeeping e permanece sem mutação de brutos.
- **Repositórios/fakes sem contrato de taxas** → verificar `replace_curve` antes
  de importar, mantendo a limpeza legada nesses casos.
- **Legado e arquivos inválidos** → `load_entry()` continua retornando miss;
  eles não são importados nem removidos, sem alteração.

## Migration Plan

Não há migração de schema nem alteração dos arquivos brutos. Após o deploy, a
próxima execução do housekeeping (por exemplo, a primeira carga/atualização de
taxas ou o fim de uma busca histórica) importa as 61 datas v2 pendentes no banco
existente e registra a verificação; a limpeza continua respeitando o TTL de 30
dias. Rollback é apenas reverter o código: as curvas já persistidas permanecem
no SQLite e os brutos seguem a política de verificação existente.
