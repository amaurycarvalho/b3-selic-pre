# Spec Delta

## ADDED Requirements

### Requirement: Histórico de taxas persistido em SQLite
O sistema SHALL usar o repositório SQLite como armazenamento histórico
estruturado das taxas SELIC Pré, importando as entradas válidas e completas do
cache bruto em `rates/*.json` sem modificar os arquivos. O cache bruto SHALL
permanecer como auditoria e fallback; entradas legadas ou incompletas SHALL
continuar tratadas como miss, sem serem importadas nem apagadas.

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

#### Scenario: Cache bruto permanece fora do banco
- **WHEN** os dados são importados ou atualizados
- **THEN** os arquivos brutos SHALL permanecer no diretório de cache, fora do SQLite

### Requirement: TTL e refresh forçado com leitura repository-first
O sistema SHALL preservar a política de TTL do cache: somente a data corrente
expira conforme o TTL configurado e datas passadas são válidas
independentemente da idade. O refresh forçado (`force=True`) SHALL ignorar a
leitura repository-first e o cache, atualizando o cache bruto e o repositório
somente quando o resultado for completo e válido.

#### Scenario: Data corrente expirada no repositório
- **WHEN** a data corrente persistida excede o TTL configurado
- **THEN** a leitura SHALL tratá-la como miss e seguir a busca normal na fonte
- **THEN** a data será atualizada no cache bruto e no repositório se o resultado for válido

#### Scenario: Data passada não expira
- **WHEN** uma data anterior à data corrente é lida do repositório
- **THEN** ela SHALL ser considerada válida independentemente da idade

#### Scenario: Refresh forçado válido atualiza cache e repositório
- **WHEN** o chamador usa `force=True` e a fonte retorna uma curva completa
- **THEN** o cache bruto e o repositório SHALL ser atualizados

#### Scenario: Refresh forçado inválido preserva o anterior
- **WHEN** o chamador usa `force=True` e a fonte retorna vazio, parcial ou inválido
- **THEN** a curva válida anterior no cache bruto e no repositório SHALL ser preservada

### Requirement: Leitura repository-first com fallback para o cache bruto
A leitura das taxas SHALL consultar primeiro o repositório local, reconstruindo-o
lazy a partir do cache bruto válido quando necessário. Se o repositório não
tiver a data e houver cache bruto válido, a leitura SHALL usar o cache bruto sem
rede; a leitura somente cache NÃO SHALL criar, alterar ou remover arquivos do
cache bruto.

#### Scenario: Leitura encontra a data no repositório
- **WHEN** a data solicitada existe no repositório local
- **THEN** a curva SHALL ser lida do repositório sem acessar a rede
- **THEN** o cache bruto não SHALL ser modificado

#### Scenario: Fallback para cache bruto válido
- **WHEN** a data não está no repositório e existe entrada válida no cache bruto
- **THEN** a leitura SHALL devolver a curva do cache bruto sem acessar a rede

#### Scenario: Leitura repository-first não cria arquivos
- **WHEN** uma consulta em modo somente cache é executada com repositório vazio e sem cache bruto para a data
- **THEN** a leitura SHALL devolver ausência de dados sem criar, alterar ou remover arquivos
