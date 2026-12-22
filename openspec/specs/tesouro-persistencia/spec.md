# tesouro-persistencia Specification

## Purpose

Fornecer armazenamento estruturado do Tesouro Direto em SQLite, com importação
incremental por hash, transações atômicas, rastreabilidade de origem e
consultas/agregações que substituem os snapshots derivados.

## Requirements

### Requirement: Modelo normalizado do Tesouro Direto em SQLite
O sistema SHALL persistir produtos, vendas, recompras, cupons, vencimentos,
estoque e metadados de origem em tabelas normalizadas, identificando cada
produto por `tipo_titulo` e `vencimento`, com `vencimento` vazio para agregados
do BTD. Valores decimais SHALL usar `INTEGER` escalado exato, com escala 6 para
PU e 2 para quantidade, valor, valor de estoque e valor de estoque do BTD,
preservando nulos.

#### Scenario: Venda persistida com precisão exata
- **WHEN** uma venda com PU de até 6 casas decimais e quantidade/valor de até 2 casas é persistida e lida
- **THEN** os valores recuperados SHALL ser exatamente iguais aos originais

#### Scenario: Recompra sem PU
- **WHEN** uma recompra é persistida
- **THEN** o PU SHALL permanecer nulo e quantidade e valor SHALL ser preservados

#### Scenario: Produto reutilizado entre fontes
- **WHEN** vendas, resgates e estoque referenciam o mesmo título e vencimento
- **THEN** eles SHALL referenciar um único registro de produto

#### Scenario: Agregado BTD sem vencimento
- **WHEN** um título agregado do BTD é persistido
- **THEN** ele SHALL ser armazenado como produto com vencimento vazio e PU/quantidade nulos

#### Scenario: Precisão acima da escala é rejeitada
- **WHEN** um valor tem mais casas decimais do que a escala do campo
- **THEN** a importação SHALL rejeitar o valor sem arredondamento implícito

### Requirement: Identidade e preservação de registros do Tesouro
O sistema SHALL preservar todas as linhas de origem, inclusive chaves
repetidas com valores distintos e linhas idênticas, distinguindo linhas
idênticas por ocorrência. Reimportações SHALL NOT criar duplicatas e a
sobreposição BTD SHALL NOT gerar registros duplicados de meses já cobertos pelo
CKAN.

#### Scenario: Chave repetida com valores distintos
- **WHEN** o mesmo título, vencimento e data aparecem mais de uma vez com PU, quantidade ou valor diferentes
- **THEN** todas as linhas SHALL permanecer persistidas

#### Scenario: Linhas idênticas na origem
- **WHEN** o arquivo contém duas linhas exatamente iguais
- **THEN** ambas SHALL permanecer persistidas com ocorrências distintas

#### Scenario: Reimportação não duplica
- **WHEN** o mesmo conteúdo de origem é processado novamente
- **THEN** nenhuma linha nova SHALL ser inserida

#### Scenario: BTD não duplica mês do CKAN
- **WHEN** BTD e CKAN contêm o mesmo mês
- **THEN** a consulta de estoque SHALL manter apenas o registro do CKAN para esse mês

### Requirement: Importação incremental por hash e transacional
A importação SHALL validar integralmente a origem antes de gravar, calcular o
hash do conteúdo bruto e ignorar reimportação quando o hash não mudou. Em
mudança de hash, a substituição dos dados daquela origem SHALL ocorrer em uma
única transação; falha SHALL reverter tudo e preservar os dados anteriores e o
arquivo bruto.

#### Scenario: Conteúdo inalterado é ignorado
- **WHEN** o hash do arquivo bruto é igual ao último importado para a origem
- **THEN** nenhuma linha SHALL ser reescrita e os dados existentes SHALL permanecer

#### Scenario: Mudança substitui a origem atomicamente
- **WHEN** o hash do arquivo bruto muda e a validação é integralmente bem-sucedida
- **THEN** somente as linhas daquela origem SHALL ser substituídas na transação

#### Scenario: Erro de validação preserva dados anteriores
- **WHEN** uma entrada inválida é encontrada antes da importação
- **THEN** os dados anteriores da origem SHALL permanecer intactos

#### Scenario: Falha de escrita reverte e preserva o bruto
- **WHEN** uma falha de persistência ocorre durante a substituição
- **THEN** a transação SHALL ser revertida, os dados anteriores preservados e o arquivo bruto mantido

#### Scenario: Escritas concorrentes serializam
- **WHEN** dois processos importam a mesma origem simultaneamente
- **THEN** as escritas SHALL ser serializadas sem duplicar nem corromper dados

### Requirement: Reprocessamento a partir dos arquivos brutos

Quando o banco estiver vazio, sem dados para uma origem ou com hash diferente
do arquivo bruto em cache, o sistema SHALL reconstruir os dados normalizados a
partir dos arquivos brutos disponíveis sem acessar a rede, e os arquivos brutos
SHALL permanecer fora do banco e não SHALL ser alterados pela importação.

#### Scenario: Banco vazio com cache bruto
- **WHEN** o banco não contém dados do Tesouro e existe cache bruto válido dentro do TTL
- **THEN** a origem SHALL ser importada do cache sem requisição de rede

#### Scenario: Cache bruto diverge do banco
- **WHEN** o arquivo bruto em cache tem hash diferente do registrado
- **THEN** a origem SHALL ser reprocessada a partir do arquivo bruto

#### Scenario: Sem cache bruto
- **WHEN** não existe cache bruto para a origem
- **THEN** a leitura SHALL tratar a origem como ausente, sem erro de rede e sem apagar dados válidos de outras origens

#### Scenario: Sem cache bruto após expiração
- **WHEN** não existe cache bruto porque ele expirou e o banco contém a origem
- **THEN** a leitura usa o SQLite sem erro de rede
- **THEN** os dados válidos não são apagados

#### Scenario: Sem cache bruto e banco vazio
- **WHEN** não existe cache bruto para a origem e o banco está vazio
- **THEN** a leitura trata a origem como ausente, sem erro de rede e sem apagar dados válidos de outras origens

#### Scenario: Arquivos brutos fora do banco
- **WHEN** os dados são importados ou reprocessados
- **THEN** os arquivos CSV e o cache BTD permanecem no diretório de cache, fora do SQLite, enquanto retidos

### Requirement: Consultas e agregações via repositório
Serviços de aplicação SHALL consultar dados do Tesouro somente por contratos de
repositório, sem SQL nem `sqlite3`. As consultas SHALL filtrar por período,
mês, tipo de resgate e título, somar valores escalados exatamente e retornar
ordenação determinística, sem `float` e sem `AVG` para valores financeiros.

#### Scenario: Filtro e ordenação determinísticos
- **WHEN** vendas ou resgates são consultados por período e título
- **THEN** o resultado SHALL respeitar os filtros e a ordenação definida

#### Scenario: Soma financeira exata
- **WHEN** valores são agregados por título, família ou período
- **THEN** a soma SHALL ser feita sobre inteiros escalados e convertida para `Decimal` no resultado, sem `float`

#### Scenario: Estoque de um mês não soma meses
- **WHEN** o estoque é agregado para um mês
- **THEN** somente os registros daquele mês SHALL compor o total

#### Scenario: Nenhum SQL na aplicação
- **WHEN** os módulos de `application` e `domain` são inspecionados
- **THEN** eles SHALL NOT importar `sqlite3` nem conter comandos SQL

### Requirement: Metadados de origem e rastreabilidade
O sistema SHALL registrar por origem lógica o hash do arquivo importado e do
documento de origem, instantes de download/verificação/importação, contagem de
linhas, primeira e última data e identificadores/URLs de recurso. Para o BTD,
SHALL registrar também o mês de referência, a data de publicação e as URLs da
página e do anexo.

#### Scenario: Metadados de recurso CSV
- **WHEN** vendas, recompras, cupom, vencimentos ou estoque são importados
- **THEN** os metadados SHALL conter dataset, recurso, URL, ETag, Last-Modified, timestamps, tamanho, contagem, datas e hashes

#### Scenario: Metadados do BTD
- **WHEN** o estoque do BTD é importado
- **THEN** os metadados SHALL conter mês de referência, publicação, URLs, tamanho e hash do XLSX e hash do arquivo importado

### Requirement: Limites de validação compatíveis com os dados reais
A validação SHALL aceitar a precisão e o volume observados nos arquivos reais
do Tesouro, incluindo PU com até 6 casas decimais e vendas/recompras acima de
100 mil linhas, com tetos de payload e linhas que comportem os dados atuais.
Entradas não finitas, acima da escala, acima do limite int64 ou acima dos tetos
SHALL ser rejeitadas antes da persistência.

#### Scenario: Dados reais dentro dos limites
- **WHEN** um CSV com PU de 6 casas e volume equivalente ao cache real é validado
- **THEN** o parsing SHALL aceitar os registros dentro dos tetos configurados

#### Scenario: Valor não finito ou fora do limite
- **WHEN** uma origem contém `NaN`, infinito, valor fora da escala ou acima do limite int64
- **THEN** a importação SHALL rejeitar a origem antes de gravar

#### Scenario: Payload ou linhas acima do teto
- **WHEN** o corpo ou a quantidade de linhas excede o teto validado
- **THEN** a importação SHALL rejeitar a origem antes de gravar

### Requirement: Integração sem dual-write permanente
O repositório SQLite SHALL ser a origem das consultas normalizadas e
analíticas do Tesouro, preservando o cache bruto e o cache normalizado do BTD
como insumos de aquisição e auditoria. Novos snapshots JSON derivados SHALL NOT
ser gravados como fonte paralela; a aquisição CKAN SHALL permanecer inalterada.

#### Scenario: Leitura usa repositório
- **WHEN** um comando, MCP ou sub-aba consulta vendas, resgates, estoque ou séries analíticas
- **THEN** os dados SHALL ser lidos do repositório SQLite, sem parse de CSV nem acesso à rede quando o banco está atualizado

#### Scenario: Falha de persistência não apaga cache bruto
- **WHEN** a importação falha após uma aquisição bem-sucedida
- **THEN** o arquivo bruto SHALL ser preservado e o erro SHALL ser classificado como falha de persistência, não como falha de fonte

### Requirement: Expiração do cache bruto do Tesouro

O housekeeping SHALL remover CSV, metadados e cache normalizado do BTD somente
após a origem estar persistida com `import_sha256` compatível, linhas presentes
no repositório e TTL de graça de 30 dias contado da importação verificada. A
limpeza SHALL ocorrer sob o lock do domínio, nunca em leitura somente cache, e
SHALL preservar arquivos cujo conteúdo mudou, falharam na importação ou não
seguem o formato esperado.

#### Scenario: CSV verificado expira
- **WHEN** o CSV do Tesouro foi importado com hash compatível, os dados existem no SQLite e o TTL passou
- **THEN** o CSV e seus metadados podem ser removidos
- **THEN** as consultas continuam usando o repositório

#### Scenario: BTD normalizado verificado expira
- **WHEN** o cache normalizado do BTD foi importado e o TTL de graça passou
- **THEN** o arquivo do BTD pode ser removido
- **THEN** a sobreposição de estoque permanece disponível no SQLite

#### Scenario: Hash divergente ou importação falha preserva o bruto
- **WHEN** o hash do arquivo diverge do persistido ou a importação falhou
- **THEN** o arquivo bruto não é removido

#### Scenario: Leitura não dispara limpeza
- **WHEN** o Tesouro é consultado em modo somente cache
- **THEN** nenhum arquivo bruto é removido ou alterado
