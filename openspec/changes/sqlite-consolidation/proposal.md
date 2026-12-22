# Proposal

## Why

Com os domínios migrados para SQLite, resta consolidar a arquitetura: migrar o
calendário de feriados, revisar caches derivados redundantes, medir desempenho,
ajustar índices apenas quando necessários, validar backup/restauração/
concorrência e atualizar a documentação. Isso elimina duplicações comprovadas sem
perder formatos úteis nem retenção histórica.

Proposta inicial: specs, design e tasks serão completados após a conclusão e
aprovação das fases anteriores.

## What Changes

- Criar a tabela `holidays` (data, nome, categoria e ano de origem), preservando
  a aquisição anual da ANBIMA, o TTL por recência, o fallback para o cache
  anterior e o modo degradado.
- Reavaliar os arquivos JSON de pré-cálculo e artefatos derivados; remover apenas
  os que foram substituídos com segurança pelo SQLite e manter os que oferecem
  benefício mensurável de desempenho ou são formato de intercâmbio útil, sem
  manter múltiplas representações persistentes do mesmo dado sem justificativa.
- Medir desempenho antes e depois (inicialização, consulta de histórico SELIC,
  carregamento das sub-abas do Tesouro, séries econômicas, agregações
  históricas, atualização, memória e tamanho do banco) e criar índices somente
  para consultas efetivamente relevantes.
- Definir retenção por domínio de forma explícita, distinguindo dados
  persistentes, reconstruíveis, cache temporário e arquivos brutos para
  auditoria, sem exclusão automática sem regra de negócio.
- Validar backup, restauração e concorrência após todos os domínios migrados.
- Atualizar a documentação: README, CONTRIBUTING, fontes externas, arquitetura,
  estrutura de diretórios, política de cache e persistência, backup,
  restauração, migrações, recuperação, testes e desenvolvimento local,
  explicitando o que fica no SQLite e o que permanece em arquivos.
- Fora de escopo: alterar fontes de dados, regras financeiras ou a política de
  retenção histórica das funcionalidades existentes.

## Capabilities

### New Capabilities
- Nenhuma capability nova: a consolidação altera capacidades existentes e a
  fundação `local-database`.

### Modified Capabilities
- `calendario-feriados`: feriados passam a ser persistidos em `holidays`,
  preservando aquisição anual, fallback, TTL e housekeeping.
- `local-database`: política de retenção por domínio, índices orientados a
  consultas reais e validação final de backup/restauração/concorrência.
- `disk-cache`: remoção ou manutenção justificada dos arquivos derivados
  redundantes, preservando o cache bruto para auditoria.
- `market-data-cache`: artefatos derivados revisados para manter apenas os que
  têm benefício comprovado.
- `tesouro-analise`: snapshots derivados revisados frente às consultas SQL,
  mantendo regras financeiras e retenção de três anos.

## Impact

- Código: `infrastructure/persistence/repositories/calendar_repository.py`,
  migração do cache de feriados, remoção controlada de artefatos derivados,
  índices e ajustes de consulta, benchmarks.
- Testes: desempenho medido, retenção, remoção/invalidação de derivados, backup/
  restauração/concorrência completos e regressão funcional.
- Documentação: `README.md`, `CONTRIBUTING.md`, `docs/misc/persistence.md`,
  `docs/misc/datasources.md` e demais documentos de arquitetura/operação.
- Depende de: `sqlite-persistence-foundation`, `sqlite-tesouro-migration`,
  `sqlite-market-series` e `sqlite-b3-selic-history`.
