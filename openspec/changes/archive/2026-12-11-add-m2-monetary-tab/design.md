# Design

## Context

Ver `proposal.md` para a motivação. O código atual já resolve praticamente todos
os problemas de infraestrutura necessários:

- `infrastructure/market/bcb_client.py` consulta qualquer série do SGS.
- `infrastructure/market/raw_cache.py` + `raw_snapshot.py` persistem snapshot
  normalizado por fonte com hash canônico e escrita atômica.
- `infrastructure/market/precompute_cache.py` guarda artefatos derivados
  invalidados por hash, com lock e housekeeping.
- `infrastructure/reserves/` é o molde completo de uma série secundária única
  (adapter BCB, fábrica com namespace, housekeeping de snapshot).
- `presentation/gui/shell.py` usa `LazyTabRegistry` para abas top-level e
  `CambioOuroTab` para um sub-notebook lazy.

Restrições relevantes: M2 é mensal, defasado (~2 meses), a série 27810 começa em
2001-07 e o housekeeping atual do cache de mercado assume 3 anos.

## Goals / Non-Goals

**Goals:**

- Reaproveitar a pilha de cache existente, sem criar um segundo mecanismo.
- Manter a nova lógica de série/indicadores headless e compartilhável com a
  futura change de CLI/MCP.
- Introduzir a aba top-level sem tocar no comportamento das abas existentes.

**Non-Goals:**

- CLI, MCP e exportação (change `add-m2-cli-mcp`).
- Previsão/projeção do M2 ou análise de regime.
- Alterar a cadência ou a retenção das séries diárias existentes.

## Decisions

### Namespace de cache dedicado `m2`

Usar `MarketRawCache` (snapshot) e `MarketPrecomputeCache` com
`namespace="m2"`. Alternativa descartada: um cache JSON ad-hoc, que perderia
TTL, hash canônico, lock e housekeeping já testados.

A série bruta é um snapshot único por fonte (`bcb_sgs_27810` e
`bcb_sgs_27842`), não arquivos por data. O `SnapshotMixin` hoje amarra
`ATIVO_RESERVAS` em `_point_from_item` e importa constantes de
`application/reserves`. Será generalizado para receber `ativo`, `unidade`,
`metodo` e `source` por parâmetro, mantendo os defaults atuais para não quebrar
reservas.

### Merge primária + fallback por data

Carregar as duas séries no refresh e mesclar por data:

```
fallback (27842)  ->  base
primaria (27810)  ->  sobrepoe por data
resultado         ->  um ponto por data, origem preservada
```

A primária vence em datas coincidentes; o fallback só preenche datas ausentes na
primária. Se a primária falhar por completo, a série usa o fallback e o status
marca a degradação. Alternativa descartada: usar fallback só em falha total, que
deixaria lacunas internas da primária sem preenchimento.

### Retenção e TTL fora do cache genérico

`MarketConfig` e o housekeeping de mercado continuam com 3 anos por padrão. O
namespace `m2` declara `RETENCAO_ANOS = 12`, aplicada no `M2Config` e no
housekeeping do snapshot (que já aceita `years`). A retenção conta a partir da
maior data disponível.

O TTL de 7 dias para o mês corrente não se encaixa no `raw_ttl` por minutos:
a decisão de buscar a fonte fica no controller do M2, comparando o mês do maior
ponto com o mês corrente. Meses fechados são imutáveis. Alternativa descartada:
estender o `raw_ttl` global, que introduziria semântica mensal num componente
compartilhado com séries diárias.

### Pré-cálculo e janelas

O pré-cálculo do M2 guarda a série retida e os indicadores que não dependem da
janela (nível atual, YoY, MoM). A janela (6m/1a/3a/5a/10a) é aplicada na leitura
a partir da série retida e não entra na chave do pré-cálculo. Alternativa
descartada: um artefato por janela, que multiplicaria artefatos sem ganho — a
filtragem de até 120 pontos é barata.

O hash canônico cobre pares `(data, valor)`, origem por ponto, `schema_version` e
parâmetros de cálculo; a origem entra no hash porque 27810 e 27842 têm
semânticas diferentes.

### Busca incremental mensal

Buscar a partir da última data em cache recuando uma sobreposição configurável
(padrão de 1 mês, via `shift_months`) para capturar revisões. `Atualizar` força
a recarga da janela retida. Alternativa descartada: sobreposição em dias úteis
(usada nas séries diárias), que não expressa bem uma série mensal.

### Apresentação

- `presentation/monetario_tab.py`: controller headless (cache-only primeiro,
  refresh no `Atualizar`).
- `presentation/m2_view_model.py`, `m2_chart_data.py`, `charts_m2.py`: opções,
  status e dados de gráfico.
- `presentation/gui/monetario_tab.py`: widgets, combobox de janela, checkbox
  base 100 e statusbar, no padrão de `ReservesSubTab`.
- Registro em `presentation/gui/tabs.py`/`shell.py` entre `cambio` e
  `feriados`, com fábrica lazy.

Gráfico: eixo principal em R$ trilhões; YoY em eixo secundário; checkbox
normaliza a série para 100 no primeiro ponto da janela.

### Hover pela posição X

O hover do M2 identifica a coluna de data mais próxima do cursor (distância só
no eixo X) e mostra o nível do M2 e a YoY 12m daquela data, em vez de exigir que
o cursor esteja perto do ponto no plano XY. Como a YoY usa `twinx`, os pontos de
hover são compartilhados entre o eixo principal e o secundário, mas o tooltip é
ancorado e medido no eixo principal. Alternativa descartada: hover euclidiano
atual, que falha sobre o eixo secundário e em colunas altas/baixas da série.

## Risks / Trade-offs

- **Mistura de 27842 (ajustado sazonalmente) com 27810 (bruto)** -> o fallback
  só preenche datas ausentes e cada ponto carrega a origem; o gráfico pode
  marcar pontos de fallback. A leitura deve tratar a série como "M2 com
  preenchimento".
- **Defasagem de ~2 meses do 27810** -> a janela de 6 meses começa no maior mês
  publicado, não no mês corrente; o status informa a data de referência.
- **TTL literal de 7 dias para o mês corrente** -> com a defasagem, o mês mais
  recente normalmente é fechado e imutável; revisões só entram no `Atualizar`
  forçado (que refaz a sobreposição). Mitigação: a sobreposição padrão de 1 mês
  é sempre buscada no refresh.
- **Budget de testes de UI** -> priorizar testes headless do controller, view
  model e cache; marcar como `@pytest.mark.ui` apenas o necessário.
- **Generalização do snapshot** -> risco de regressão em reservas; defaults
  preservam o comportamento e testes de reservas devem rodar.

## Migration Plan

- Sem migração de dados: namespace `m2` nasce vazio e a primeira abertura mostra
  estado vazio orientando `Atualizar`.
- Rollback: remover o registro da aba; os arquivos do namespace `m2` ficam
  inertes e podem ser apagados sem afetar outras séries.

## Open Questions

Nenhuma pendente que altere specs, abordagem ou tarefas.
