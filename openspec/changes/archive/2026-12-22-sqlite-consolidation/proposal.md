# Proposal

## Why

Com os domínios migrados para SQLite, resta consolidar a arquitetura: migrar o
calendário de feriados, revisar caches derivados redundantes, medir desempenho buscando oportunidades de otimização de performance via o banco,
ajustar índices apenas quando necessários, verificar oportunidades de indices de banco, validar backup/restauração/
concorrência e atualizar a documentação. Isso elimina duplicações comprovadas sem
perder formatos úteis nem retenção histórica.

Proposta inicial: specs, design e tasks serão completados após a conclusão e
aprovação das fases anteriores.

## What Changes

- Persistir o calendário em `holiday_years` (metadados anuais, TTL e cache
  negativo) e `holidays` (data, nome, ano e categoria por linha, distinguindo
  `ANBIMA` de `B3`), preservando aquisição anual, fallback, TTL e housekeeping;
  importar o JSON legado classificando os recessos B3 conhecidos.
- Reavaliar os arquivos JSON de pré-cálculo e artefatos derivados; remover os
  que foram substituídos com segurança pelo SQLite e manter apenas os que
  oferecem benefício mensurável de desempenho ou são formato de intercâmbio
  útil, com justificativa registrada, sem manter múltiplas representações
  persistentes do mesmo dado.
- Implementar housekeeping automático dos dados brutos já persistidos no
  SQLite, com TTL de graça pós-verificação (30 dias; 90 dias para M2 e snapshots
  mensais), apagando somente após hash/linhas verificados, transação concluída
  e sob o lock do domínio; o histórico normalizado no SQLite permanece.
- Medir desempenho antes e depois (inicialização, consulta de histórico SELIC,
  carregamento das sub-abas do Tesouro, séries econômicas, agregações
  históricas, atualização, memória e tamanho do banco), corrigir consultas que
  impedem range scan ou que carregam histórico completo para obter o último
  registro, e criar índices somente para consultas efetivamente relevantes e
  comprovadas por medição.
- Fazer a housekeeping dos testes legados: remover ou adaptar testes de caches
  JSON substituídos pelo SQLite e de artefatos derivados removidos, mantendo a
  cobertura funcional no caminho SQLite e sem aumentar o orçamento de testes UI.
- Validar backup, restauração e concorrência após todos os domínios migrados,
  inclusive com o cache bruto expirado.
- Atualizar a documentação: README, CONTRIBUTING, fontes externas, arquitetura,
  estrutura de diretórios, política de cache e persistência, backup,
  restauração, migrações, recuperação, testes e desenvolvimento local,
  explicitando o que fica no SQLite, o que permanece em arquivos e a janela de
  retenção do bruto.
- Fora de escopo: alterar fontes de dados, regras financeiras ou a retenção
  histórica normalizada das funcionalidades existentes; a retenção dos arquivos
  brutos passa a ser temporária conforme a política acima.

## Capabilities

### New Capabilities

- Nenhuma capability nova: a consolidação altera capacidades existentes e a
  fundação `local-database`.

### Modified Capabilities

- `calendario-feriados`: feriados persistidos em `holiday_years` e `holidays`,
  com categoria `ANBIMA`/`B3` por linha, preservando aquisição anual, fallback,
  TTL, housekeeping e migração do JSON legado.
- `local-database`: política de retenção por domínio, housekeeping de brutos
  migrados com TTL, índices orientados a consultas reais, desempenho medido e
  validação final de backup/restauração/concorrência.
- `disk-cache`: housekeeping dos `rates/*.json` com TTL pós-migração e operação
  repository-first quando o bruto expira.
- `market-data-cache`: housekeeping de brutos por domínio, revisão de
  artefatos derivados e manutenção justificada apenas dos que têm benefício
  comprovado.
- `mercado-persistencia`: histórico normalizado preservado e retenção do cache
  bruto definida por TTL pós-verificação.
- `tesouro-persistencia`: cache bruto preservado enquanto dentro da janela de
  graça pós-importação; reconstrução e recuperação após expiração dependem do
  SQLite/backup.
- `selic-pre-historico`: cache bruto com TTL pós-migração, mantendo o histórico
  normalizado no SQLite e a leitura repository-first.
- `tesouro-analise`: cache bruto de atualização com expiração controlada e
  snapshots analíticos derivados revisados frente às consultas SQL, mantendo
  regras financeiras e retenção de três anos.

## Impact

- Código: `infrastructure/persistence/repositories/calendar_repository.py`,
  migração do cache de feriados, housekeeping de brutos por domínio, remoção
  controlada de artefatos derivados, ajustes de consultas e índices,
  benchmarks.
- Testes: desempenho medido, retenção/TTL, remoção/invalidação de derivados,
  backup/restauração/concorrência completos, regressão funcional e limpeza dos
  testes legados.
- Documentação: `README.md`, `CONTRIBUTING.md`, `docs/misc/persistence.md`,
  `docs/misc/datasources.md` e demais documentos de arquitetura/operação.
- Depende de: `sqlite-persistence-foundation`, `sqlite-tesouro-migration`,
  `sqlite-market-series` e `sqlite-b3-selic-history`.
