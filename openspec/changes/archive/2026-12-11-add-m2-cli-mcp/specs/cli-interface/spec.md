# Spec Delta

## ADDED Requirements

### Requirement: Subcomando m2

A CLI SHALL aceitar o subcomando `m2` para consultar ou exportar a série mensal
do agregado M2. O subcomando SHALL aceitar `--inicio`, `--fim`,
`--janela 6m|1a|3a|5a|10a`, `--formato csv|json`, `--indicadores`,
`--base-100`, `--saida`, `--no-cache` e `--atualizar`. Sem `--atualizar` nem
`--no-cache`, o comando NÃO SHALL acessar a rede.

#### Scenario: Janela padrão

- **WHEN** o usuário executa `m2` sem `--inicio` e `--fim`
- **THEN** a saída SHALL cobrir os 12 meses anteriores à maior data em cache

#### Scenario: Janela de dez anos

- **WHEN** o usuário executa `m2 --janela 10a`
- **THEN** a saída SHALL cobrir até 120 meses anteriores à maior data em cache

#### Scenario: Atualização antes da saída

- **WHEN** o usuário executa `m2 --atualizar`
- **THEN** a CLI SHALL buscar as séries 27810 e 27842 antes de emitir a saída
- **THEN** a CLI SHALL gravar o cache e disparar o pré-cálculo

#### Scenario: Sem rede por padrão

- **WHEN** o usuário executa `m2` sem `--atualizar` e sem `--no-cache`
- **THEN** nenhuma requisição de rede SHALL ser iniciada

#### Scenario: Sem dados em cache

- **WHEN** não há dados para a janela solicitada
- **THEN** a CLI SHALL encerrar com código `1` e mensagem em `stderr`
- **THEN** a mensagem SHALL orientar o uso de `--atualizar`

#### Scenario: Datas inválidas

- **WHEN** `--inicio` ou `--fim` está fora do formato `AAAA-MM-DD`
- **THEN** a CLI SHALL encerrar com código `2`
- **THEN** nenhuma busca SHALL ser iniciada

#### Scenario: Início posterior ao fim

- **WHEN** `--inicio` é posterior a `--fim`
- **THEN** a CLI SHALL encerrar com código `2`

### Requirement: Formatos e saída do subcomando m2

O CSV SHALL usar delimitador `;`, datas ISO e colunas
`DATA;VALOR;UNIDADE;ORIGEM;METODO`. O JSON SHALL conter `janela`, `serie`,
`indicadores`, `origem` e `gerado_em`. Com `--base-100`, a série SHALL ser
normalizada para 100 no primeiro ponto da janela. As regras de `--saida` SHALL
seguir o subcomando `exportar`, com nomes padrão `m2-serie.csv` e `m2.json`.

#### Scenario: CSV de série

- **WHEN** `m2` é executado sem `--formato json`
- **THEN** a saída SHALL ser o CSV de série
- **THEN** os valores numéricos SHALL usar ponto decimal

#### Scenario: JSON estruturado

- **WHEN** `m2 --formato json` é executado
- **THEN** a saída SHALL ser um objeto JSON com série, indicadores e origem

#### Scenario: Base 100

- **WHEN** `m2 --base-100` é executado
- **THEN** o primeiro ponto da janela SHALL ter valor 100
- **THEN** os demais pontos SHALL ser proporcionais a esse primeiro

#### Scenario: Um artefato vai para stdout

- **WHEN** `--saida` não é informado
- **THEN** o artefato SHALL ser impresso no stdout

#### Scenario: Nomes padrão em diretório

- **WHEN** `--saida` é um diretório
- **THEN** o arquivo SHALL ser `m2-serie.csv` ou `m2.json`, conforme o formato

#### Scenario: Falha de escrita

- **WHEN** o caminho de `--saida` não pode ser gravado
- **THEN** a CLI SHALL encerrar com código `1` e mensagem em `stderr`
