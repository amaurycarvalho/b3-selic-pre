# Design

## Context

Ver `proposal.md` para motivação. Hoje a aba `SELIC Pré` guarda em `self.historical_data` apenas as 5 datas retornadas por `CachedB3Client.fetch_historical_rates` (`EVOLUTION_DAYS = [28, 21, 14, 7, 0]`), enquanto `DiskCache` persiste um JSON por data e expõe `list_entries()` e `get(..., read_only=True)`. Os renderizadores em `presentation/charts.py` recebem um mapeamento `date_str -> list[RateRecord]`, mas o ciclo de setas usa `% 5`, e as regras de estilo/3D são descritas em torno de 5 curvas.

## Goals / Non-Goals

**Goals:**
- Selecionar curvas adicionais já existentes no cache sem tocar no fluxo de busca/gravação da B3.
- Manter `Semanal` + `30 dias` idêntico às 5 curvas atuais.
- Suportar `N` curvas nos gráficos 2D/3D com legenda e estilos previsíveis.
- Manter a lógica de seleção/agregação fora de Tk, testável sem UI.

**Non-Goals:**
- Alterar TTL, retries, fontes, contratos de rede ou a quantidade de datas buscadas na evolução.
- Filtrar/alterar a cópia CSV, a análise lateral ou os dados da curva base.
- Alterar os eixos X ou a semântica do eixo Y além da autoescala pelas curvas exibidas.
- Adicionar dependências externas.

## Decisions

### 1. Seleção em módulo headless de aplicação

Criar um módulo puro em `application` (ex.: `evolution_sampling.py`) que recebe `base_date`, `window`, `sampling`, as datas em cache e um leitor somente leitura de registros, devolvendo um mapeamento ordenado `label -> list[RateRecord]`.

- A leitura do disco fica atrás de uma porta/adaptador (método no cliente ou wrapper) que usa `DiskCache.list_entries()` e `DiskCache.get(date, read_only=True)`.
- O módulo não importa Tk/matplotlib/rede; a GUI apenas passa o estado dos combos e renderiza o resultado.
- Alternativa descartada: ler o cache diretamente no mixin Tk, que misturaria I/O e apresentação e dificultaria testes.

### 2. Janela e regras de alvo

- `30/60/90/180/360 dias` filtram datas do cache em `[base - N dias, base]`; `Tudo` usa todas as datas em cache `<= base`.
- `Semanal`: alvos `base - 7k` (`k >= 0`); `Quinzenal`: `base - 14k`; `Mensal`: alvos mensais de calendário antes da base.
- Resolução do alvo: aplicar `resolve_business_day` existente; se a data resolvida não estiver em cache, escolher a data em cache mais próxima dentro da janela, empate preferindo a mais antiga; deduplicar preservando ordem cronológica.
- `Fibonacci`: data-base (`0`) + Fibonacci em dias (`1, 2, 3, 5, 8, ...`) limitados à janela, com as mesmas regras de resolução/proximidade/deduplicação.
- `Aleatório`: `ceil(0.10 * total)` com mínimo 1; seed determinístico derivado de `base_date`, janela e conjunto de datas em cache, para não reshuffle em redraws. A data-base não é forçada.
- `Mediana`: dividir a janela em 5 intervalos iguais de tempo; para cada intervalo, agrupar as datas em cache e calcular `statistics.median` das taxas por `day252`; no caso `Tudo`, o span é da data em cache mais antiga até a base. Cada intervalo vira uma curva sintética com chave/rótulo `Mediana inicio..fim`; intervalos vazios são omitidos.
- Alternativa descartada para `Mediana`: escolher apenas a data mediana de cada grupo; não agrega dados e se aproxima da amostragem mensal.

### 3. Ordem/camadas e estilos com `N` curvas

- Os renderizadores passam a aceitar `N` entradas ordenadas; para `Mediana`, a ordenação usa o índice do intervalo, não a ordem lexicográfica do rótulo.
- Em 2D, o gradiente/alpha/linewidth de 5 passos é aplicado às 5 curvas mais recentes; curvas mais antigas reutilizam os parâmetros da 5ª mais recente. Para `N <= 5`, o comportamento atual é mantido.
- Em 3D, `Z = 0..N-1` (mais recente em 0); a fórmula de espessura é ancorada nas 5 mais recentes e as mais antigas repetem a espessura da 5ª. O Y usa os rótulos das curvas na ordem das camadas.
- O ciclo de setas troca `% 5` por `% N` (mantendo `N = 5` idêntico) e continua desenhando no máximo uma seta por tick.
- Alternativa descartada: escalar gradiente/espessura para `N`; com muitas curvas os extremos ficariam visualmente distorcidos e o usuário pediu explicitamente o reaproveitamento da 5ª.

### 4. Fluxo da GUI e persistência

- Adicionar os dois `ttk.Combobox` na linha de opções de `SelicPreTab`, desabilitados quando a evolução não está ativa, no mesmo padrão dos demais controles bloqueáveis.
- Alterar um combo persiste o valor em `settings.json` (chaves dedicadas) e chama o redraw sem rede.
- A carga continua chamando `fetch_historical_rates` sem mudanças; após a carga, o conjunto exibido é recalculado a partir do cache + seleção. `copy_data` e a análise lateral continuam recebendo `self.historical_data` completo.
- Alternativa descartada: substituir `historical_data` pelo subconjunto filtrado; isso alteraria exportação/análise sem necessidade.

## Risks / Trade-offs

- **[Muitas curvas com janela `Tudo`]** → A legenda fica densa e o 3D recebe muitos rótulos; mitigar reduzindo a fonte da legenda quando necessário e registrando o limite visual, sem cortar curvas (requisito pede exibir tudo).
- **[Curvas sintéticas de `Mediana` não têm data única]** → Usar rótulo de período e garantir ordenação por índice de intervalo nos renderizadores, evitando quebra da ordem no 3D.
- **[Cache pode estar esparso em janelas longas]** → Aplicar proximidade dentro da janela e omitir alvos/intervalos sem dados; o estado vazio existente cobre a ausência total.
- **[Mudança de cache durante a sessão]** → Recalcular a seleção a cada carga/redraw usando leitura somente leitura; o seed aleatório é estável para o mesmo conjunto de datas.

## Migration Plan

- Sem migração de dados; o cache atual já é compatível.
- Alterações são apenas de apresentação/aplicação e specs; rollback é reverter os arquivos da change.
- Testes: unitários headless para janela/amostragens/proximidade/mediana/random; testes de renderização para `N > 5` e `N = 5` (legenda, estilos, setas, Z); testes de view-model/GUI sem Tk para persistência e não-regressão da carga.
