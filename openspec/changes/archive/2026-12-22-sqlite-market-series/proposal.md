# Proposal

## Why

Hoje as séries econômicas e financeiras (câmbio, ouro, reservas e M2) e as
expectativas Focus estão espalhadas em caches JSON por fonte/artefato, cada uma
com formato e metadados próprios. Consolidá-las em uma estrutura uniforme no
SQLite facilita consultas combinadas e análises futuras, preservando os
adaptadores atuais e as regras de unidade e fallback.

Proposta inicial: specs, design e tasks serão completados após a conclusão e
aprovação das fases anteriores.

## What Changes

- Criar `market_series` (identificador, nome, descrição, unidade, fonte primária,
  fonte alternativa, periodicidade, regras de interpretação e escala) e
  `market_observations` (`series_id`, `reference_date`, valor exato conforme
  codec decimal, unidade, fonte efetiva e `fetched_at`), com chave única
  compatível com a identidade real de cada observação.
- Modelar expectativas Focus separadamente (`publication_date`, ano/indicador de
  referência, estatística/mediana e origem), preservando a distinção entre data
  da observação e data de divulgação.
- Consolidar as séries: câmbio (BCB SGS 1, B3 oficial, futuros DOL e Focus),
  ouro (XAU/USD do Yahoo e conversão para R$/g), reservas internacionais
  (BCB SGS 13621, US$ milhões) e M2 (BCB SGS 27810 com fallback 27842).
- Implementar repositórios por série/domínio preservando adaptadores, fontes
  primárias e alternativas, unidades e conversões, sem converter ausências em
  zero, registrando a fonte efetiva e mantendo o fallback de último valor
  válido quando aplicável.
- Implementar importação incremental preservando históricos existentes.
- Migrar artefatos pré-calculados para consultas SQL somente quando houver
  benefício comprovado, comparando com a implementação anterior e mantendo os
  caches atuais até equivalência/desempenho comprovados.
- Fora de escopo: alterar fontes, unidades, fórmulas, TTLs ou regras de
  aquisição.

## Capabilities

### New Capabilities
- `mercado-persistencia`: registro uniforme de séries e observações de mercado
  em SQLite, incluindo expectativas Focus com data de publicação e origem.

### Modified Capabilities
- `cambio-ouro`: observações de câmbio/ouro persistidas e consultadas via
  repositório, preservando conversões e proveniência.
- `reservas-cambiais`: série de reservas persistida com fonte, unidade e
  histórico preservados.
- `monetary-m2`: série do M2 com fonte primária/fallback persistida e consultada
  via repositório.
- `market-data-cache`: cache bruto permanece e os derivados passam a ser
  candidatos à migração por consulta SQL quando comprovado o benefício.

## Impact

- Código: `infrastructure/persistence/repositories/market_repository.py`,
  migrações de schema, `application/market`, `application/reserves`,
  `application/m2` e fábricas de composição.
- Testes: todas as séries migradas, unidades/conversões preservadas, Focus
  modelado corretamente, ausência de perda de observações, fallback,
  atualização, indisponibilidade de fonte e comparação com a implementação
  anterior.
- Documentação: `docs/misc/persistence.md` e `docs/misc/datasources.md`.
- Depende de: `sqlite-persistence-foundation`.
