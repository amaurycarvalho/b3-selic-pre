# Spec Delta: calendario-feriados

## MODIFIED Requirements

### Requirement: Cache por ano com TTL por recência

O sistema SHALL persistir os feriados em SQLite, com uma tabela de metadados por
ano (origem, URL, instante de extração, TTL, publicado) e linhas de feriado por
data, nome e categoria. Anos passados publicados SHALL ser imutáveis; o ano
corrente e anos futuros SHALL usar TTL curto; ano futuro ainda não publicado
SHALL usar cache negativo com TTL.

#### Scenario: Cache fresco evita nova carga
- **WHEN** o ano existe no repositório, é válido e está dentro do TTL
- **THEN** o sistema reutiliza o cache sem acessar a ANBIMA

#### Scenario: Cache do ano corrente expira
- **WHEN** o ano corrente está além do TTL curto
- **THEN** a próxima carga de dados SHALL revalidar o ano na ANBIMA

#### Scenario: Ano futuro ainda não publicado
- **WHEN** a ANBIMA não publica o ano futuro solicitado
- **THEN** o sistema grava um marcador negativo com TTL
- **THEN** novas cargas NÃO SHALL consultar o mesmo ano antes do TTL

#### Scenario: Metadados anuais preservados
- **WHEN** um ano é lido do repositório
- **THEN** o sistema expõe origem, URL, instante de extração, TTL e estado de publicação
- **THEN** a leitura não altera o banco nem arquivos

### Requirement: Fallback para cache anterior e modo degradado

Quando a ANBIMA falhar, o sistema SHALL reutilizar o cache persistido anterior do
ano, marcado como defasado. Sem cache algum para o ano, o sistema SHALL aplicar
apenas a regra de fim de semana e SHALL expor o estado `calendario_indisponivel`.

#### Scenario: Falha usa cache anterior
- **WHEN** a ANBIMA falha e existe cache anterior para o ano no repositório
- **THEN** o sistema usa o cache anterior
- **THEN** o estado do calendário é marcado como defasado

#### Scenario: Sem cache, fim de semana apenas
- **WHEN** a ANBIMA falha e não existe cache para o ano
- **THEN** o sistema trata sábado e domingo como não úteis
- **THEN** o estado do calendário é `calendario_indisponivel`
- **THEN** a carga de dados NÃO SHALL ser bloqueada

#### Scenario: Fallback não depende do JSON legado
- **WHEN** o JSON bruto legado já expirou e existe o ano no repositório
- **THEN** o sistema usa o cache persistido sem recriar arquivos

### Requirement: Housekeeping de três anos

O sistema SHALL remover do repositório os anos fora do intervalo
`[ano_corrente - 3, ano_corrente + 1]` após uma atualização bem-sucedida. O
housekeeping NUNCA SHALL remover o ano usado pela operação corrente e SHALL
executar a remoção de forma atômica.

#### Scenario: Anos antigos são removidos
- **WHEN** o ano corrente é 2026 e existe registro de 2021
- **THEN** o housekeeping remove os metadados e feriados de 2021
- **THEN** mantém 2023, 2024, 2025, 2026 e 2027

#### Scenario: Corrupção não interrompe a limpeza
- **WHEN** um registro ou arquivo de ano não pode ser lido
- **THEN** o housekeeping o ignora e continua os demais

#### Scenario: Ano corrente preservado
- **WHEN** o ano usado pela operação está dentro da janela
- **THEN** ele não é removido pelo housekeeping

#### Scenario: Falha na limpeza
- **WHEN** a remoção falha
- **THEN** os dados de anos dentro da janela permanecem intactos
- **THEN** a falha é registrada sem interromper a consulta do calendário

### Requirement: Concorrência e escrita atômica

A gravação do ano SHALL ocorrer em transação atômica e protegida por lock
dedicado. Leituras somente de cache NÃO SHALL gravar, renomear, remover ou
importar dados.

#### Scenario: Cargas concorrentes usam o mesmo cache
- **WHEN** duas cargas tentam atualizar o mesmo ano ao mesmo tempo
- **THEN** o lock evita gravação concorrente
- **THEN** a segunda carga reutiliza o resultado da primeira

#### Scenario: Leitura não altera o cache
- **WHEN** a CLI ou o MCP lê o calendário em modo somente cache
- **THEN** nenhum registro nem arquivo do calendário é criado, alterado ou removido

## ADDED Requirements

### Requirement: Categoria de origem por feriado

O sistema SHALL classificar cada feriado com categoria `ANBIMA` ou `B3`. Os
feriados obtidos da página anual da ANBIMA SHALL ter categoria `ANBIMA`; os
recessos complementares de 24/12 e 31/12 adicionados pelo sistema SHALL ter
categoria `B3`. Listagens e exportações SHALL informar a origem de cada item.

#### Scenario: Feriado da página anual
- **WHEN** um feriado é obtido da página da ANBIMA
- **THEN** sua categoria é `ANBIMA`

#### Scenario: Recesso B3
- **WHEN** o ano tem 24/12 ou 31/12 em dia útil e não há feriado ANBIMA nessas datas
- **THEN** o recesso é armazenado com categoria `B3`
- **THEN** a listagem e a exportação o identificam como `B3`

#### Scenario: Categoria persistida e recuperada
- **WHEN** um ano é gravado e lido novamente
- **THEN** cada feriado preserva sua categoria original

### Requirement: Migração do cache JSON legado de feriados

O sistema SHALL importar para o repositório os anos válidos existentes no JSON
legado sem modificá-los durante a importação. Os recessos B3 conhecidos SHALL ser
classificados como `B3`; os demais feriados como `ANBIMA`. Arquivos inválidos,
corrompidos ou com esquema desconhecido SHALL ser ignorados como miss.

#### Scenario: Ano legado válido é importado
- **WHEN** existe `holidays/{ano}.json` válido e o ano ainda não está no repositório
- **THEN** metadados e feriados são importados
- **THEN** o arquivo JSON permanece inalterado durante a importação

#### Scenario: Recessos legados classificados
- **WHEN** o JSON legado contém os recessos conhecidos de 24/12 ou 31/12
- **THEN** eles são importados com categoria `B3`
- **THEN** os demais feriados recebem categoria `ANBIMA`

#### Scenario: Legado inválido ignorado
- **WHEN** o arquivo legado não decodifica ou usa esquema desconhecido
- **THEN** ele é tratado como miss
- **THEN** nenhum ano parcial é gravado

#### Scenario: Importação não reescreve dados existentes
- **WHEN** o ano já está persistido no repositório
- **THEN** a importação não sobrescreve os dados existentes

### Requirement: Expiração do cache bruto de feriados

O arquivo JSON legado de feriados SHALL poder ser removido pelo housekeeping
somente após o ano estar persistido com sucesso no repositório e após um TTL de
graça de 30 dias contado da verificação da migração. Arquivos corrompidos ou fora
do padrão SHALL ser ignorados; leituras somente cache NÃO SHALL removê-los.

#### Scenario: Bruto verificado expira
- **WHEN** o ano está persistido, os dados conferem e o TTL de graça passou
- **THEN** o arquivo JSON legado pode ser removido
- **THEN** o calendário continua disponível no repositório

#### Scenario: Migração não verificada preserva o bruto
- **WHEN** o ano não está persistido ou a importação falhou
- **THEN** o arquivo JSON legado é preservado

#### Scenario: Leitura não remove o bruto
- **WHEN** o calendário é consultado em modo somente cache
- **THEN** nenhum arquivo JSON é removido
