# Proposal

## Why

O histórico SELIC Pré é hoje armazenado em um arquivo JSON por data no cache de
disco e consultado por leitura de arquivos. Usar SQLite como repositório
histórico estruturado permite consultas locais por data, intervalo e prazo,
unicidade por data e prazo, rastreabilidade de origem e evolução histórica, sem
refazer requisições desnecessárias à B3.

Proposta inicial: specs, design e tasks serão completados após a conclusão e
aprovação das fases anteriores.

## What Changes

- Criar a tabela `b3_selic_rates` com `reference_date`, `day_252`, `day_360`,
  taxa exata (estratégia híbrida: valor operacional escalado + representação
  original, conforme design da fundação), `source` e `fetched_at`; chave única
  `(reference_date, day_252, day_360)`, preservando precisão e origem.
- Migrar o histórico existente em cache (`rates/*.json`) para o SQLite e
  persistir cada data nova somente após aquisição e validação completas, em uma
  única transação por data; não gravar resultados vazios, incompletos ou
  inválidos.
- Preservar em `b3_client`/adaptadores: `GetList` para data corrente,
  `GetDownloadFile` para datas anteriores, fallback de `GetDownloadFile` para
  `GetList`, paginação e validação de completude, retry/backoff, classificação
  de erros, timeout e isolamento de falhas por data.
- Implementar consultas por data específica, intervalo, dia útil (252), dia
  corrido (360), evolução histórica e amostragem diretamente no repositório
  local, sem requisições externas.
- Manter na aba SELIC Pré os controles existentes (janelas de 30 dias até Tudo,
  Semanal, Fibonacci, Quinzenal, Mensal, Aleatório e Mediana) e os rótulos de
  origem `API B3`, `Arquivo oficial B3` e `Histórico B3`.
- Fora de escopo: alterar a lógica de aquisição da B3, regras de completude ou
  rótulos; remover o cache bruto (permanece para auditoria).

## Capabilities

### New Capabilities
- `selic-pre-historico`: repositório local estruturado de taxas SELIC Pré com
  unicidade, origem, persistência incremental e consultas/amostragens locais.

### Modified Capabilities
- `b3-rate-source`: origem/rotulagem e persistência dos registros validados,
  mantendo seleção de fonte, fallback e completude.
- `disk-cache`: histórico de taxas migrado para o repositório SQLite, mantendo
  leitura tolerante e housekeeping do cache.
- `curve-evolution`: evolução histórica e amostragem consultam o repositório
  local preservando rótulos e equivalência dos gráficos.
- `desktop-rate-browser`: consulta e amostragem em modo cache-only passam a usar
  o repositório local sem requisições desnecessárias.

## Impact

- Código: `infrastructure/persistence/repositories/b3_repository.py`, migrações,
  importação do histórico existente, `application/use_cases.py`,
  `application/evolution_*`, `application/chart_data.py`, `presentation` e
  fábricas.
- Testes: completude, duplicidade, concorrência, fallback, equivalência de
  gráficos/amostragens, ausência de requisições desnecessárias e migração do
  histórico.
- Documentação: `docs/misc/persistence.md`, `docs/misc/datasources.md` e
  `docs/misc/cli.md`.
- Depende de: `sqlite-persistence-foundation`.
