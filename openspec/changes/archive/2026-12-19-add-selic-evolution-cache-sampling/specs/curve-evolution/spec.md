# Spec Delta

## ADDED Requirements

### Requirement: Evolution cache window selection

O subconjunto de curvas de evolução SHALL ser montado a partir das datas válidas do cache local limitadas à data-base, lidas em modo somente leitura. O combobox de janela SHALL oferecer `30 dias` (default), `60 dias`, `90 dias`, `180 dias`, `360 dias` e `Tudo`; uma janela de `N dias` inclui datas em cache entre `base_date - N dias` e `base_date`, e `Tudo` inclui todas as datas em cache até `base_date`.

#### Scenario: Janela filtra o cache
- **WHEN** a janela é `30 dias` e existem datas em cache de 10, 25 e 40 dias antes da base
- **THEN** apenas as datas de 10 e 25 dias entram na seleção

#### Scenario: Janela Tudo usa o cache completo
- **WHEN** a janela é `Tudo`
- **THEN** todas as datas em cache até a data-base entram na seleção

### Requirement: Periodic sampling (Semanal, Quinzenal, Mensal)

O estilo `Semanal` (default) SHALL gerar alvos a cada 7 dias antes da data-base, incluindo o alvo `0` (base, 7, 14, 21, 28, ...); `Quinzenal` SHALL usar alvos a cada 14 dias; `Mensal` SHALL usar alvos mensais de calendário antes da base. Cada alvo SHALL respeitar o limite da janela.

#### Scenario: Semanal em 30 dias reproduz as 5 curvas atuais
- **WHEN** a amostragem é `Semanal` e a janela é `30 dias` com os alvos atuais em cache
- **THEN** as datas selecionadas são base, 7, 14, 21 e 28 dias antes, resolvidas para dia útil

#### Scenario: Alvos quinzenais e mensais respeitam a janela
- **WHEN** a amostragem é `Quinzenal` ou `Mensal`
- **THEN** apenas os alvos dentro da janela selecionada são considerados

### Requirement: Target resolution and deduplication for sampled dates

Cada alvo de amostragem SHALL ser resolvido pela regra existente de dia útil. Se a data resolvida não estiver em cache, o sistema SHALL usar a data em cache mais próxima dentro da janela (empate prefere a mais antiga). Alvos resolvidos para a mesma data SHALL ser deduplicados.

#### Scenario: Alvo sem entrada em cache usa proximidade
- **WHEN** o alvo resolvido não existe no cache mas há datas em cache na janela
- **THEN** o sistema escolhe a data em cache mais próxima do alvo
- **WHEN** duas datas em cache empatam em distância
- **THEN** o sistema escolhe a mais antiga

#### Scenario: Alvos duplicados são deduplicados
- **WHEN** dois alvos resolvem para a mesma data em cache
- **THEN** a seleção contém uma única entrada para essa data

### Requirement: Fibonacci sampling

O estilo `Fibonacci` SHALL selecionar a data-base (`0`) mais os alvos em dias antes da base correspondentes à sequência de Fibonacci `1, 2, 3, 5, 8, 13, 21, 34, ...`, limitados à janela e submetidos às mesmas regras de resolução de dia útil, proximidade no cache e deduplicação da amostragem periódica.

#### Scenario: Sequência de Fibonacci em 30 dias
- **WHEN** a amostragem é `Fibonacci` e a janela é `30 dias`
- **THEN** os alvos considerados são 0, 1, 2, 3, 5, 8, 13 e 21 dias antes da base
- **THEN** os alvos que resolvem para a mesma data são deduplicados

### Requirement: Random sampling

O estilo `Aleatório` SHALL selecionar `ceil(10%)` das datas em cache dentro da janela, com mínimo de 1 data, usando uma seleção estável para a mesma combinação de data-base, janela e conjunto de datas em cache. A data-base não SHALL ser forçada a entrar na seleção.

#### Scenario: Quantidade aleatória é 10% arredondado para cima
- **WHEN** há 22 datas em cache na janela
- **THEN** o sistema seleciona 3 datas

#### Scenario: Seleção estável entre redraws
- **WHEN** o gráfico é redesenhado sem mudar data-base, janela nem cache
- **THEN** o mesmo subconjunto de datas é mantido

### Requirement: Median sampling

O estilo `Mediana` SHALL dividir a janela em 5 intervalos iguais de tempo e gerar até 5 curvas sintéticas, uma por intervalo, calculando a mediana da taxa por `day252` entre as datas em cache do intervalo (com quantidade par, média dos dois valores centrais). Intervalos sem datas em cache SHALL ser omitidos. No caso `Tudo`, a janela SHALL abranger da data em cache mais antiga até a data-base. Cada curva sintética SHALL ter rótulo de período no formato `Mediana YYYY-MM-DD..YYYY-MM-DD`.

#### Scenario: Janela dividida em 5 momentos
- **WHEN** a amostragem é `Mediana` com janela de 90 dias e há datas em cache nos 5 intervalos
- **THEN** o gráfico recebe 5 curvas sintéticas, uma por intervalo de 18 dias

#### Scenario: Mediana por vencimento
- **WHEN** um intervalo contém datas em cache com taxas 10,0, 12,0 e 14,0 para o mesmo `day252`
- **THEN** a taxa da curva sintética nesse `day252` é 12,0

#### Scenario: Intervalo vazio é omitido
- **WHEN** um dos 5 intervalos não contém datas em cache
- **THEN** apenas as curvas dos intervalos com dados são geradas

## MODIFIED Requirements

### Requirement: Curve evolution chart rendering
The system SHALL provide `render_curve_evolution(fig, date_rates)` plotting `N` average-rate curves per year with gradient coloring and quiver arrows. The five most recent curves SHALL use the existing five-step gradient, alpha and linewidth ramp; older curves SHALL reuse the fifth most recent curve's style, and arrow cycling SHALL use modulus `N`.

#### Scenario: Five curves with gradient are plotted
- **WHEN** `render_curve_evolution` is called with data for 5 dates
- **THEN** the chart shows 5 lines in the range years 0-20, with the oldest curve having the lightest color and the newest (base date) having the darkest color

#### Scenario: Curves beyond five reuse the fifth style
- **WHEN** `render_curve_evolution` is called with data for more than 5 dates
- **THEN** the 5 most recent curves use the existing five-step gradient, alpha and linewidth ramp
- **THEN** curves older than the fifth most recent reuse the color, alpha and linewidth of the fifth most recent curve

#### Scenario: Quiver arrows at key maturities
- **WHEN** the evolution chart is rendered
- **THEN** quiver arrows are drawn at maturities 0, 1, 2, 3, 5, 10, 15, 20 showing consecutive rate transitions from oldest to newest date
- **AND** at most one arrow is drawn per tick position, cycling through transitions by offset with modulus `N` for `N` curves

#### Scenario: Arrow direction indicates rate movement
- **WHEN** rates increased between consecutive dates at a given maturity
- **THEN** the arrow at that maturity points upward (positive V component)
- **WHEN** rates decreased
- **THEN** the arrow points downward (negative V component)

#### Scenario: Base date curve is visually prominent
- **WHEN** the evolution chart is rendered
- **THEN** the most recent curve uses a solid line with width >= 2.0 and full opacity

#### Scenario: Historical curves use fading alpha
- **WHEN** the evolution chart is rendered with up to 5 dates
- **THEN** each historical curve has lower alpha and thinner line width than the next more recent curve

#### Scenario: Y-axis auto-scales to fit all data
- **WHEN** the evolution chart is rendered
- **THEN** the Y-axis range is automatically set to include all displayed curves with margins

#### Scenario: X-axis ranges from year 0 to year 20
- **WHEN** the evolution chart is rendered
- **THEN** the X-axis shows integer ticks from 0 to 20

### Requirement: Legend identifies each date
The evolution chart SHALL display a legend mapping each line color/alpha to its label, which SHALL be the date in ISO format for sampled cache curves or `Mediana YYYY-MM-DD..YYYY-MM-DD` for synthetic median curves.

#### Scenario: Legend shows date labels
- **WHEN** the evolution chart is rendered with `N` sampled dates
- **THEN** the legend contains `N` entries showing each date in ISO format (YYYY-MM-DD)

#### Scenario: Legend shows median period labels
- **WHEN** the evolution chart is rendered with `Mediana`
- **THEN** the legend contains one entry per generated interval with the label `Mediana YYYY-MM-DD..YYYY-MM-DD`
