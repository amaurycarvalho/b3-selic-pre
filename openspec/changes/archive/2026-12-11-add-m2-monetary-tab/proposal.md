# Proposal

## Why

A aplicação já acompanha juros, câmbio, reservas e ouro, mas não expõe a expansão
monetária. O agregado M2 (meios de pagamento amplos) é um indicador direto da
liquidez e da "inflação monetária" e depende apenas de endpoints gratuitos do
BCB já usados pelo projeto. Sem ele, falta ao usuário a leitura do estoque de
dinheiro que sustenta as demais classes de ativo.

## What Changes

- Nova aba top-level `Monetário`, posicionada entre `Câmbio e Reserva` e
  `Feriados`, construída de forma lazy e sem rede na primeira exibição.
- Série mensal do M2 carregada do BCB SGS **27810** (primária) com fallback no
  SGS **27842**; a primária sobrepõe o fallback quando houver ponto na mesma data.
- Combobox de janela com `6 meses`, `1 ano`, `3 anos`, `5 anos` e `10 anos`,
  com padrão `1 ano`.
- Visualização principal do nível nominal em R$ trilhões, com variação de 12
  meses (YoY) como leitura secundária e um checkbox para exibir em base 100.
- Cache dedicado à série mensal: retenção de **12 anos**, TTL de **7 dias** para
  o mês corrente e imutável para meses fechados, com pré-cálculo invalidado por
  hash.
- CLI e MCP ficam fora desta change; entram em `add-m2-cli-mcp`, a ser
  implementada depois.

## Capabilities

### New Capabilities
- `monetary-m2`: ingestão do agregado M2 (primária 27810 + fallback 27842),
  merge por data com precedência da primária, janelas de acompanhamento,
  indicadores (nível nominal, variação 12m, base 100), cache/retenção/TTL
  próprios e visualização da aba `Monetário`.

### Modified Capabilities
- `app-tabs`: incluir a aba top-level `Monetário` entre `Câmbio e Reserva` e
  `Feriados`, com construção lazy, sem rede na primeira exibição e com estado
  preservado ao alternar de aba.
- `market-data-cache`: tornar a retenção do housekeeping configurável por
  namespace de fonte (padrão de três anos), permitindo que o namespace `m2`
  retenha doze anos.

## Impact

- Novos módulos headless em `application/m2/` e adaptadores/caches em
  `infrastructure/m2/`.
- Nova apresentação em `presentation/` (`monetario_tab.py`, view model, chart
  data e renderizador matplotlib) e wiring em `presentation/gui/`.
- Generalização do snapshot de cache para aceitar o ativo e a retenção do
  namespace, hoje amarrados ao ativo de reservas.
- Deltas de spec para `monetary-m2`, `app-tabs` e `market-data-cache`.
- Testes headless do serviço e de cache; testes de UI marcados com
  `@pytest.mark.ui` dentro do orçamento existente.
