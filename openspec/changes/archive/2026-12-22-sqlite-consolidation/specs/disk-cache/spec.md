# Spec Delta: disk-cache

## MODIFIED Requirements

### Requirement: Automatic housekeeping of old cache files

O sistema SHALL remover automaticamente os arquivos brutos `rates/*.json` cuja
curva já foi persistida com verificação no repositório, após um TTL de graça de
30 dias contado da persistência verificada. O TTL SHALL ser configurável. A
remoção NÃO SHALL apagar dados do repositório nem arquivos não verificados.

#### Scenario: Old cache files are removed during load
- **WHEN** o sistema conclui uma carga ou atualização bem-sucedida
- **THEN** arquivos brutos verificados e com TTL de graça vencido são removidos
- **THEN** arquivos recentes ou não verificados são preservados

#### Scenario: Unverified raw file is preserved
- **WHEN** o arquivo bruto não tem curva correspondente persistida ou a importação falhou
- **THEN** o arquivo SHALL NOT ser removido

#### Scenario: max_age_days is configurable
- **WHEN** o sistema é inicializado com um TTL de graça diferente do padrão
- **THEN** o housekeeping usa o valor configurado

#### Scenario: Corrupted filenames are ignored
- **WHEN** um arquivo do cache não segue o padrão de data ou está corrompido
- **THEN** ele é ignorado sem interromper o housekeeping

#### Scenario: Raw removal preserves repository history
- **WHEN** um arquivo `rates/*.json` é removido pelo housekeeping
- **THEN** as curvas e metadados correspondentes permanecem consultáveis no SQLite

### Requirement: Histórico de taxas persistido em SQLite

O sistema SHALL usar o repositório SQLite como armazenamento histórico
estruturado das taxas SELIC Pré, importando as entradas válidas e completas do
cache bruto em `rates/*.json` sem modificar os arquivos. O cache bruto SHALL
permanecer como auditoria e fallback enquanto dentro do TTL de graça pós-
migração; após expirar, o histórico SHALL permanecer no SQLite. Entradas legadas
ou incompletas SHALL continuar tratadas como miss, sem serem importadas nem
apagadas.

#### Scenario: Entrada válida é importada para o histórico
- **WHEN** existe uma entrada de cache completa e válida para uma data e ela ainda não está no repositório
- **THEN** a curva SHALL ser importada para o repositório com origem e horário de extração do cache
- **THEN** o arquivo JSON SHALL permanecer no cache bruto

#### Scenario: Entrada legada continua miss
- **WHEN** um arquivo de cache não possui metadados de completude ou usa esquema legado
- **THEN** ele SHALL ser tratado como miss no cache bruto e não SHALL ser importado para o repositório

#### Scenario: Histórico sobrevive ao housekeeping
- **WHEN** o housekeeping remove um arquivo antigo de `rates/`
- **THEN** a curva correspondente SHALL permanecer consultável no repositório

#### Scenario: Histórico sobrevive à expiração do TTL
- **WHEN** o arquivo bruto verificado é removido após o TTL de graça
- **THEN** a curva correspondente continua no repositório
- **THEN** a leitura da data não acessa a rede

#### Scenario: Cache bruto permanece fora do banco
- **WHEN** os dados são importados ou atualizados
- **THEN** os arquivos brutos SHALL permanecer no diretório de cache, fora do SQLite, enquanto retidos

## ADDED Requirements

### Requirement: Operação com cache bruto expirado

Quando o arquivo bruto de taxas já não existe por expiração do TTL, o sistema
SHALL continuar usando o repositório SQLite como fonte para consultas, evolução,
amostragem e MCP, sem tratar a ausência como repositório vazio e sem acessar a
rede em modo somente cache.

#### Scenario: Leitura repository-first sem bruto
- **WHEN** a data existe no repositório e o arquivo `rates/*.json` expirou
- **THEN** a leitura retorna a curva do repositório
- **THEN** nenhum arquivo de cache é criado ou exigido

#### Scenario: Modo somente cache sem bruto
- **WHEN** o modo somente cache consulta uma data ausente do repositório e sem arquivo bruto
- **THEN** a leitura informa ausência de dados
- **THEN** nenhuma requisição de rede é feita
