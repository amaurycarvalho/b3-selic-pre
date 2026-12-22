# Proposal

## Why

Os dados normalizados do Tesouro Direto vivem hoje em CSVs brutos e snapshots
analíticos JSON independentes. Migrá-los para SQLite viabiliza consultas
estruturadas, importação incremental e agregações consistentes, preservando os
CSVs originais e os mecanismos de aquisição. É o primeiro domínio escolhido por
oferecer o maior ganho analítico.

A fundação `sqlite-persistence-foundation` já foi concluída e arquivada. O
profiling read-only dos caches reais validou volumes, escalas, nulos e
identidades: a PU usa até 6 casas decimais, quantidade/valor/valor de estoque
usam 2 casas, vendas e recompras já superam 100 mil linhas por recurso e o BTD
traz ruído de ponto flutuante no `valor_estoque` que exige normalização
explícita para centavos antes da persistência.

## What Changes

- Fazer profiling read-only dos CSVs reais já em cache (vendas, recompra, cupom,
  vencimento, estoque, estoque-btd) para validar precisão decimal, magnitude,
  nulos e identidade/unicidade dos registros antes de fixar o schema e as
  escalas.
- Criar tabelas normalizadas em SQLite: `treasury_products`, `treasury_sales`,
  `treasury_redemptions`, `treasury_coupons`, `treasury_maturities`,
  `treasury_inventory` e `source_metadata` (metadados de origem,
  rastreabilidade e atualização).
- Importar os CSVs existentes e novos a partir do cache bruto, com validação
  integral antes da importação, transação atômica, hash SHA-256 para detectar
  mudanças, reimportação evitada quando o conteúdo não mudou, preservação dos
  dados anteriores em erro e reprocessamento a partir dos arquivos brutos.
- Migrar progressivamente os snapshots analíticos (`estoque`, `demanda`,
  `fluxo`) para consultas SQL, preservando as regras existentes: estoque por
  `Valor Estoque`, demanda por `Valor`, fluxo líquido por vendas menos recompras
  antecipadas, cupons e vencimentos fora do fluxo líquido, retenção de três
  anos e a ressalva sobre `Valor Estoque`.
- Comparar resultados novos com os snapshots anteriores para garantir
  equivalência funcional e não alterar conceitos/critérios financeiros.
- Integrar o repositório SQLite via portas/fábricas mantendo os arquivos brutos,
  sem dual-write permanente e sem alterar a aquisição CKAN.
- Fora de escopo: remover derivados redundantes (fase 5), alterar regras
  financeiras ou a descoberta/download do Tesouro.

## Capabilities

### New Capabilities
- `tesouro-persistencia`: armazenamento estruturado do Tesouro Direto em SQLite,
  importação incremental por hash com atomicidade e consultas/agregações
  substituindo os snapshots derivados.

### Modified Capabilities
- `tesouro-direto`: origem dos dados normalizados e importação a partir do cache
  bruto.
- `tesouro-analise`: snapshots analíticos passam a ser consultas/agregações
  sobre o repositório, mantendo regras e equivalência.
- `tesouro-estoque`: estoque persistido e consultado via repositório.
- `tesouro-estoque-btd`: estoque normalizado do BTD persistido e sobreposto sem
  substituição.
- `tesouro-resgates`: recompra, cupom e vencimento persistidos e consultados via
  repositório.
- `tesouro-analise-gui`: carregamento lazy das sub-abas, troca de janela e
  preparação após atualização passam a consultar o repositório SQL em vez dos
  snapshots JSON derivados, mantendo estados, janelas e status.

## Impact

- Código: `infrastructure/persistence/repositories/tesouro_repository.py`,
  migrações de schema, `application/tesouro`, fábricas de composição e
  adaptadores de leitura.
- Testes: importação incremental/atômica, falhas e recuperação, integridade,
  ausência de duplicidades, equivalência com snapshots e regressão da GUI/CLI.
- Documentação: `docs/misc/persistence.md` e `docs/misc/datasources.md`.
- Depende de: `sqlite-persistence-foundation`.
