## Purpose

Allow users to visualize how the SELIC Pré interest rate curve has moved over time by superimposing multiple historical curves and showing arrow indicators for rate changes at key maturities.

## Requirements

### Requirement: Average rate per year computation
The system SHALL provide a function `average_rate_by_year(records)` that computes the arithmetic mean of `min_rate` and `max_rate` for each year, using the output of `consolidate_by_year`.

#### Scenario: Average rate matches midpoint of min and max
- **WHEN** given records that consolidate to `{year: 0, min_rate: 14.0, max_rate: 15.0}`
- **THEN** the function returns `{0: 14.5}`

### Requirement: Multi-date historical rate fetch via GetDownloadFile
The system SHALL provide a function `fetch_rates_download(date_str)` that uses the B3 `GetDownloadFile` endpoint (base64-encoded CSV) and a function `fetch_historical_rates(base_date)` that fetches SELIC Pré rates for 5 dates: the base date and 7, 14, 21, 28 days prior. The base date SHALL already be resolved to a business day. Each of the 7, 14, 21 and 28-day targets SHALL be resolved to the previous business day when it falls on a weekend or holiday, and targets that resolve to the same date SHALL be deduplicated. The base date SHALL use `GetList` when it is the current date. Earlier dates SHALL use `GetDownloadFile` as the primary source and `GetList` only as a fallback after the CSV retries are exhausted. Every date SHALL use the empty-response retry policy and the completeness validation defined by the B3 rate source contract. A date that remains unavailable after all retries and fallback SHALL be reported and SHALL NOT be cached.

#### Scenario: GetDownloadFile returns parsed RateRecords
- **WHEN** `fetch_rates_download("2026-06-09")` is called and the B3 returns valid base64 CSV
- **THEN** it returns a `list[RateRecord]` with `day252`, `day360` and `rate` parsed from the CSV columns

#### Scenario: Fetch returns rates for all 5 dates
- **WHEN** `fetch_historical_rates("2026-06-17")` is called and all 5 resolved dates have data
- **THEN** it returns a dict mapping each of the 5 resolved date strings to their respective `list[RateRecord]`

#### Scenario: Fetch uses parallel requests with progress callback
- **WHEN** the multi-date fetch is in progress
- **THEN** an optional `progress_callback(completed, total)` is called after each date completes

#### Scenario: Today uses GetList
- **WHEN** the base date is the current date
- **THEN** that date is fetched with `GetList` and not with `GetDownloadFile`

#### Scenario: Empty GetDownloadFile falls back to GetList
- **WHEN** `GetDownloadFile` remains empty for a historical date after all retries
- **THEN** the system falls back to `fetch_reference_rates(date, page_size=100)` with retry and completeness validation

#### Scenario: Unavailable date is reported and not cached
- **WHEN** a historical date remains empty after `GetDownloadFile` retries and the `GetList` fallback
- **THEN** the date is reported as unavailable and no cache entry is written for it

#### Scenario: Incomplete GetList collection is rejected
- **WHEN** the `GetList` fallback collects fewer records than `page.totalRecords` after the allowed retries
- **THEN** the system reports a communication failure for that date instead of using the partial collection

#### Scenario: Holiday target is resolved before any request
- **WHEN** a 7, 14, 21 or 28-day target falls on a holiday or weekend
- **THEN** the target is replaced by the previous business day
- **THEN** no request is made for the non-business date

#### Scenario: Duplicate resolved targets are collapsed
- **WHEN** two targets resolve to the same business day
- **THEN** the evolution mapping contains a single entry for that date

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

### Requirement: Detailed evolution rendering as alternative view
The system SHALL provide `render_detailed_evolution(fig, date_rates)` alongside the existing `render_curve_evolution` as an alternative rendering path for curve evolution data, selected based on the active radio button when evolution is enabled.

#### Scenario: Detailed evolution is selected via radio button
- **WHEN** evolution checkbox is ON and "Curva curta" radio is selected
- **THEN** `render_detailed_evolution` is called instead of `render_curve_evolution`

### Requirement: 3D rendering mode available from consolidated evolution
When the evolution checkbox and 3D checkbox are both ON and the "Curva longa" radio is selected, the system SHALL render the consolidated evolution data as a 3D surface instead of 2D lines.

#### Scenario: 3D checkbox enables 3D consolidated rendering
- **WHEN** evolution checkbox is ON
- **AND** 3D checkbox is ON
- **AND** "Curva longa" radio is selected
- **THEN** `render_3d_evolution(fig, historical_data, consolidated=True)` is called instead of `render_curve_evolution`

### Requirement: Evolution charts tolerate empty and missing data

The evolution chart renderers and the GUI view-model SHALL handle an empty historical mapping, empty per-date record lists and missing dates without raising an exception. If no usable historical date exists, the chart SHALL show the empty-data message or fall back to the active base view. If some dates are available, the chart SHALL render the available curves and the status bar SHALL identify the unavailable dates.

#### Scenario: Empty historical mapping renders the empty state
- **WHEN** `render_curve_evolution`, `render_detailed_evolution` or `render_3d_evolution` receives an empty mapping
- **THEN** the chart shows the empty-data message and no exception is raised

#### Scenario: A date with an empty record list is skipped
- **WHEN** the historical mapping contains a date whose record list is empty
- **THEN** that date is not plotted and the remaining dates are rendered without an exception

#### Scenario: All dates empty falls back to the base view
- **WHEN** the GUI has evolution active but no historical date contains records
- **THEN** the view-model selects the active base view and the chart shows the empty-data message

#### Scenario: Missing dates are reported
- **WHEN** the historical mapping has fewer than five usable dates
- **THEN** the status bar lists the unavailable dates and the available curves remain visible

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

### Requirement: Evolução histórica e amostragem via repositório local
A evolução histórica SHALL consultar primeiro o repositório local de taxas,
reconstruindo-o lazy a partir do cache bruto válido quando necessário. A janela
de visualização e os estilos de amostragem SHALL operar sobre as datas e curvas
do repositório local, sem requisições de rede, preservando a equivalência da
seleção, os rótulos de legenda e os estados vazios existentes.

#### Scenario: Janela e amostragem leem o repositório local
- **WHEN** o usuário seleciona uma janela (`30 dias` a `Tudo`) e um estilo de amostragem
- **THEN** as datas e curvas SHALL ser selecionadas a partir do repositório local
- **THEN** nenhuma requisição de rede SHALL ser feita

#### Scenario: Datas presentes no repositório não são buscadas novamente
- **WHEN** a janela de evolução inclui datas já persistidas no repositório
- **THEN** essas curvas SHALL ser usadas sem acesso à B3
- **THEN** somente datas ausentes poderão seguir o fluxo de aquisição existente

#### Scenario: Equivalência dos estilos de amostragem
- **WHEN** `Semanal`, `Quinzenal`, `Mensal`, `Fibonacci`, `Aleatório` ou `Mediana` é aplicado sobre o mesmo conjunto de curvas
- **THEN** as datas ou curvas sintéticas selecionadas SHALL ser equivalentes às da seleção anterior
- **THEN** os rótulos de legenda (datas ISO e `Mediana YYYY-MM-DD..YYYY-MM-DD`) SHALL ser preservados

#### Scenario: Janela Tudo usa o histórico persistido
- **WHEN** a janela `Tudo` é selecionada e o repositório contém datas mais antigas que o cache bruto retido
- **THEN** essas datas SHALL estar disponíveis para a seleção no repositório
- **THEN** nenhuma requisição de rede SHALL ser disparada pela seleção

#### Scenario: Sem datas na janela permanece estado vazio
- **WHEN** não há datas válidas na janela selecionada
- **THEN** o resultado SHALL ser vazio, sem exceção e sem requisição de rede
