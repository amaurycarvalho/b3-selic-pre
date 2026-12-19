# Proposal

## Why

Na aba `SELIC Pré`, a evolução da curva exibe sempre as mesmas 5 datas carregadas pela busca histórica, mesmo quando há dezenas de curvas já disponíveis no cache local. O usuário não consegue explorar janelas maiores nem reduzir ou agregar as curvas exibidas sem alterar o processo de carga da B3.

## What Changes

- Adicionar dois comboboxes na aba `SELIC Pré`, ao lado das opções de visualização:
  - **Janela de visualização dos dados**: `30 dias` (default), `60 dias`, `90 dias`, `180 dias`, `360 dias`, `Tudo`.
  - **Estilo de amostragem**: `Semanal` (default), `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório`, `Mediana`.
- Os comboboxes selecionam apenas um subconjunto das curvas já existentes no cache local, em modo somente leitura. A carga/atualização das fontes externas continua buscando e gravando as mesmas 5 datas de hoje, sem alteração.
- `Semanal` com janela de `30 dias` reproduz exatamente as 5 curvas atuais (alvos base, 7, 14, 21 e 28 dias antes).
- `Fibonacci` usa a sequência 1, 2, 3, 5, 8, ... como deslocamentos em dias a partir da data-base.
- `Aleatório` seleciona 10% das datas em cache na janela (arredondado para cima, mínimo 1), de forma estável entre redraws.
- `Mediana` divide a janela em 5 intervalos iguais de tempo e gera uma curva sintética por intervalo com a mediana da taxa por `day252`.
- A seleção afeta apenas a legenda e os gráficos de evolução 2D e 3D (eixo X permanece fixo como hoje; Y continua com autoescala pelas curvas exibidas). Cópia de dados e análise lateral continuam usando o histórico completo carregado.
- Renderizadores passam a suportar `N` curvas: as 5 mais recentes mantêm o gradiente/espessura atuais e as mais antigas reutilizam os parâmetros da 5ª; setas generalizam o ciclo de `% 5` para `% N`.
- Janela e amostragem são persistidas em `settings.json`, com fallback `30 dias` / `Semanal`.

## Capabilities

### New Capabilities

- (nenhuma)

### Modified Capabilities

- `desktop-rate-browser`: adiciona os dois comboboxes de janela e amostragem da evolução e define que apenas legenda/gráficos são filtrados, sem alterar a carga dos dados.
- `curve-evolution`: define a seleção de datas no cache por janela e estilo de amostragem (Semanal, Fibonacci, Quinzenal, Mensal, Aleatório, Mediana) e generaliza a renderização para `N` curvas.
- `curve-evolution-detailed`: generaliza a evolução detalhada para `N` curvas com os mesmos parâmetros visuais após a 5ª curva e setas adaptadas a `N`.
- `curve-evolution-3d`: generaliza a superfície 3D para `N` camadas (Z=0 mais recente até N-1 mais antiga), mantendo os parâmetros visuais da 5ª camada para as mais antigas.

## Impact

- Código afetado: `presentation/gui/selic_pre_tab.py`, `presentation/gui/chart.py`, `presentation/gui/fetch.py`, `presentation/chart_data.py`/novo módulo de aplicação para amostragem, `presentation/charts.py`, `presentation/view_model.py`, `presentation/settings.py` e leitura somente leitura do `DiskCache`/`CachedB3Client`.
- Sem novas dependências externas.
- Sem alteração no contrato de rede, no TTL do cache ou no fluxo de atualização das fontes.
- Risco conhecido: `Tudo` na janela com o cache atual exibe muitas curvas (legenda densa e 3D com muitos rótulos).
