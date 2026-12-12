# Spec Delta

## ADDED Requirements

### Requirement: Tool m2_serie

A tool `m2_serie` SHALL aceitar `inicio`, `fim`, `janela`
(`6m`, `1a`, `3a`, `5a`, `10a`), `base100`, `cursor` e `limite` opcionais.

A tool SHALL ler apenas o cache local e devolver itens com data, valor em
milhares de R$, unidade, origem, método e horário de extração. A resposta SHALL
incluir `nextCursor` quando houver continuação.

#### Scenario: Série do M2

- **WHEN** o cliente chama `m2_serie` para uma janela em cache
- **THEN** a resposta SHALL conter os pontos da janela
- **THEN** cada item SHALL conter valor, unidade e origem

#### Scenario: Base 100

- **WHEN** o cliente chama `m2_serie` com `base100=true`
- **THEN** o primeiro ponto da janela SHALL ter valor 100
- **THEN** os demais pontos SHALL ser proporcionais a esse primeiro

#### Scenario: Paginação

- **WHEN** há mais itens do que o limite
- **THEN** a resposta SHALL incluir `nextCursor`

#### Scenario: Sem dados

- **WHEN** não há série em cache para a janela
- **THEN** a tool SHALL devolver erro de domínio `sem_dados`
- **THEN** a tool NÃO SHALL acessar a rede

### Requirement: Tool m2_indicadores

A tool `m2_indicadores` SHALL devolver o nível atual em R$ trilhões, a variação
de 12 meses (YoY), a variação mensal (MoM) e o acumulado desde o início da
janela.

A tool SHALL ler apenas o cache local e SHALL omitir métricas cujos insumos não
estejam disponíveis.

#### Scenario: Indicadores disponíveis

- **WHEN** há dados suficientes em cache
- **THEN** a resposta SHALL conter o nível, a YoY e a MoM calculados

#### Scenario: Métrica indisponível

- **WHEN** falta histórico para uma métrica
- **THEN** apenas essa métrica SHALL ser omitida
- **THEN** as demais SHALL ser devolvidas

#### Scenario: Sem dados

- **WHEN** não há dados em cache
- **THEN** a tool SHALL devolver erro de domínio `sem_dados`

### Requirement: Tool m2_exportar

A tool `m2_exportar` SHALL aceitar `inicio`, `fim`, `janela`, `formato`
(`csv` ou `json`) e `base100`.

A tool SHALL devolver o conteúdo, o nome sugerido, o tipo de conteúdo e a lista
de datas indisponíveis, sem gravar arquivos. A tool SHALL ler apenas o cache
local.

#### Scenario: Exportação CSV

- **WHEN** o cliente chama `m2_exportar` com `formato=csv`
- **THEN** a resposta SHALL conter CSV com delimitador `;`
- **THEN** o nome sugerido SHALL ser `m2-serie.csv`

#### Scenario: Exportação JSON

- **WHEN** o cliente chama `m2_exportar` com `formato=json`
- **THEN** a resposta SHALL conter série e indicadores
- **THEN** o nome sugerido SHALL ser `m2.json`

#### Scenario: Datas indisponíveis

- **WHEN** parte da janela não possui dados
- **THEN** a resposta SHALL listar as datas indisponíveis
- **THEN** os dados disponíveis SHALL ser devolvidos

#### Scenario: Sem dados

- **WHEN** não há dados para a janela
- **THEN** a tool SHALL devolver erro de domínio `sem_dados`
