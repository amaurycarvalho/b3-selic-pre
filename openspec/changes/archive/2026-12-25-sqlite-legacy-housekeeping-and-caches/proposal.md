# Proposal

## Why

A consolidação em SQLite preservou históricos normalizados, mas ainda há caminhos
legados ativos na leitura/gravação e artefatos antigos sem housekeeping. A
auditoria local mostrou 64 datas de taxas em cache legado fora do SQLite, 314
arquivos derivados `ouro_derivado` e diretórios derivados/pré-calculados
ignorados, além de caches de gráficos de mercado ainda em arquivo e presos à
assinatura do cache bruto. Isso impede uma migração completa, dificulta explicar
omissões e deixa a aceleração dos gráficos sujeita à expiração do cache bruto.

## What Changes

- Adicionar auditoria/reporte de migração por domínio com motivos de importação
  ou de preservação, e endurecer a importação para bases legadas: validação
  estrita, importação idempotente, preservação de falhas/arquivos não migrados e
  backfill dos carimbos de verificação para dados já persistidos.
- Criar um adaptador de migração seguro para entradas legadas de taxas SELIC Pré
  (v1), sem apagar arquivos legados automaticamente e sem sobrescrever datas já
  existentes; registrar a origem legada de forma explícita.
- Retirar do caminho normal as rotinas mortas/legadas de cache em arquivo:
  `HolidayCache` e housekeepings antigos de calendário/reservas/M2, escrita de
  `ouro_derivado` no refresh e artefatos derivados legados de reservas/M2.
- Planejar housekeeping segregado para artefatos legados (calendário, Tesouro
  analytics, mercado derived, `ouro_derivado`, reservas/M2 precomputed), com
  verificação da presença no SQLite, lock, relatório/dry-run e remoção somente
  após confirmação de segurança e prazo de graça.
- Mover o cache derivado justificado do payload de mercado para uma tabela SQLite
  com chave baseada no estado normalizado do repositório (e parâmetros/schema),
  eliminando a dependência da assinatura dos arquivos brutos e preservando o
  ganho de desempenho medido; manter sob demanda os cálculos já rápidos de
  Tesouro, Reservas, M2 e SELIC Pré, sem novos caches derivados.
- Incorporar requisitos TRIMS (Targeted, Reliable, Informative, Maintainable,
  Speedy) à governança de testes e remover testes/importações órfãs de caminhos
  legados extintos, mantendo testes de migração apenas enquanto o formato legado
  for suportado.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `local-database`: auditoria e hardening da migração de caches legados,
  backfill de carimbos de verificação e housekeeping seguro de artefatos legados.
- `disk-cache`: preservação de entradas legadas em leituras e redução das
  rotinas legadas no caminho normal, mantendo o cache bruto como aquisição e
  fonte de migração.
- `selic-pre-historico`: importação explícita e auditável de entradas legadas
  válidas sem ressuscitar dados inválidos nem apagar o cache legado.
- `market-data-cache`: cache derivado de mercado em SQLite, chaveado pelo estado
  do repositório e parâmetros, e retirada de artefatos/derivados legados.
- `test-suite-performance`: requisitos TRIMS para testes e remoção de cobertura
  obsoleta de caminhos legados.

## Impact

Afeta `infrastructure/persistence` (migrações, importadores, pontes, retenção e
diagnóstico), `infrastructure/market` (pré-cálculo e cache bruto),
`infrastructure/calendar`, `infrastructure/reserves`, `infrastructure/m2`,
`presentation` (market payload/refresh e carregadores), testes headless e a
documentação de persistência/datasources. Não altera formatos externos das
fontes nem as APIs de apresentação.
