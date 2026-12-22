# Proposal

## Why

O histórico SELIC Pré pode ficar parcialmente fora do SQLite quando a GUI grava
uma data corrente com `force=True`: a escrita marca a assinatura do diretório
bruto como sincronizada sem importar as demais entradas v2 válidas, e o
housekeeping atual só remove arquivos verificados, sem importar o que ficou de
fora. O resultado local é 1 data persistida para 62 JSONs v2 válidos, com risco
de perda das outras 61 datas se o cache bruto for apagado antes de um backfill
manual.

## What Changes

- O housekeeping de taxas passa a importar, sob o mesmo lock da limpeza, as
  entradas v2 válidas ainda ausentes do repositório antes de remover arquivos
  verificados e expirados. Entradas legadas/inválidas continuam ignoradas e
  preservadas.
- Falha na importação durante o housekeeping é registrada e impede a remoção dos
  brutos, preservando o fallback.
- A gravação de uma curva deixa de marcar a assinatura global do cache bruto
  como sincronizada; a próxima sincronização/leitura repository-first detecta e
  importa as entradas v2 pendentes.
- O backfill automático evita reprocessar entradas já verificadas e reutiliza a
  assinatura/estado incremental existente para não onerar cada housekeeping.
- Testes cobrem o cenário real de repositório parcial, falha de importação,
  preservação de arquivos recém-importados, ausência de contrato de repositório
  e regressão de escrita seguida de leitura.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `disk-cache`: o housekeeping de `rates/*.json` importa entradas v2 válidas
  pendentes antes da limpeza, preserva os brutos em caso de falha e mantém as
  entradas recém-importadas durante o TTL de graça.
- `selic-pre-historico`: a importação do histórico válido do cache bruto passa a
  ser disparada também pelo housekeeping e a gravação de uma curva não oculta
  entradas v2 ainda não importadas.

## Impact

- `src/b3_selic_pre/infrastructure/disk_cache_retention.py`,
  `src/b3_selic_pre/infrastructure/disk_cache.py`,
  `src/b3_selic_pre/infrastructure/cached_client.py` e
  `src/b3_selic_pre/infrastructure/persistence/rates_bridge.py`.
- Testes de cache em disco, importação/ponte de taxas e integração de taxas.
- Documentação de persistência e retenção em `docs/misc/persistence.md` e
  `docs/misc/datasources.md`.
- Sem mudança de schema SQLite, dependências externas ou superfícies de UI.
