# Spec Delta: tesouro-persistencia

## MODIFIED Requirements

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

## ADDED Requirements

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
