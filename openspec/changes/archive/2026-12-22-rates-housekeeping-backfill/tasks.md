# Tasks

## 1. Assinatura e sincronização do bridge de taxas

- [x] 1.1 Ajustar `RateHistoryBridge.note_write()` para invalidar a assinatura em vez de marcar todo o diretório `rates/` como sincronizado, e extrair uma sincronização que assume o lock já adquirido para ser reutilizada por `ensure_ready()` e pelo housekeeping; verificar com testes em `tests/test_rates_import_bridge.py` cobrindo escrita seguida de `ensure_ready()`, importação das demais entradas v2 e preservação do comportamento idempotente.
- [x] 1.2 Manter o cache de assinatura por metadados do diretório e adicionar teste instrumentado garantindo que chamadas repetidas de sincronização sem mudança no cache não reimportam nem recalculam desnecessariamente; verificar com `pytest tests/test_rates_import_bridge.py`.

## 2. Backfill automático no housekeeping de taxas

- [x] 2.1 Integrar a sincronização de taxas ao `DiskCache.housekeeping()`/`disk_cache_retention.housekeeping()` sob o lock existente, antes da limpeza, aceitando o bridge do cliente ou construindo `RateHistoryImporter` quando o repositório expõe `replace_curve`; manter o caminho de limpeza atual para repositórios sem esse contrato e derivar o lock padrão quando necessário; verificar com testes em `tests/test_disk_cache.py` e `tests/test_rates_import_bridge.py`.
- [x] 2.2 Em falha da importação automática, registrar aviso e preservar todos os brutos sem executar remoções; garantir que entradas legadas/inválidas continuam ignoradas e inalteradas, que arquivos recém-importados não são removidos no mesmo housekeeping e que `verified_at` existente não é renovado em execuções repetidas; verificar com testes unitários e de integração de retenção em `tests/test_disk_cache.py`, `tests/test_rates_import_bridge.py` e `tests/test_rates_integration.py`.
- [x] 2.3 Passar o bridge de taxas nos pontos de chamada de housekeeping do `CachedB3Client` e confirmar que o fluxo com `force=True` (incluindo `fetch_rates_for_date` da GUI) persiste as entradas v2 pendentes na próxima execução sem backfill manual; verificar com teste de integração reproduzindo repositório parcial com múltiplas entradas v2 válidas e uma escrita forçada.
- [x] 2.4 Atualizar `docs/misc/persistence.md` e `docs/misc/datasources.md` descrevendo que o housekeeping importa entradas v2 pendentes antes da limpeza, compartilha o lock de taxas e preserva os brutos em falha; verificar que a documentação corresponde aos prazos e cenários cobertos pelos testes.

## 3. Desempenho e validação final

- [x] 3.1 Medir o custo de housekeeping repetido com um conjunto realista de entradas v2 em cópia temporária dos dados, confirmando que a assinatura evita reprocessamento quando nada mudou e avaliando o custo após uma nova gravação; ajustar a implementação se o custo for relevante e registrar o resultado na validação.
- [x] 3.2 Executar `make lint`, `make complexity`, a suíte completa `make test` (mudança toca infraestrutura compartilhada de cache/repository-first), `openspec validate rates-housekeeping-backfill --json` e confirmar que o orçamento de testes UI não aumentou.

## Workflow follow-up

- Abrir a pull request a partir da branch atual e obter aprovação antes do merge.
- Fazer Squash and Merge na `main`.
- Arquivar a change após o merge, conforme o fluxo do projeto.
