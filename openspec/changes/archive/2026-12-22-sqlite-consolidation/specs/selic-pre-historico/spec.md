# Spec Delta: selic-pre-historico

## MODIFIED Requirements

### Requirement: TTL da data corrente e retenção histórica

O sistema SHALL aplicar expiração TTL somente à data corrente, usando
`fetched_at` e `ttl_minutes`; datas passadas SHALL permanecer válidas. O
repositório SHALL preservar todo o histórico importado mesmo após o housekeeping
remover arquivos brutos antigos. O cache bruto `rates/*.json` SHALL seguir um TTL
de graça de 30 dias contado da persistência verificada no repositório,
configurável, e PODE ser removido após esse prazo sem afetar o histórico
normalizado.

#### Scenario: Data corrente expirada vira miss
- **WHEN** a entrada persistida da data corrente excede o TTL configurado
- **THEN** a leitura SHALL tratá-la como miss e buscar dados atualizados conforme o fluxo normal

#### Scenario: Histórico antigo sobrevive ao housekeeping bruto
- **WHEN** o housekeeping remove arquivos `rates/*.json` antigos
- **THEN** as linhas correspondentes no SQLite SHALL permanecer disponíveis para consulta

#### Scenario: Cache bruto verificado expira após o TTL
- **WHEN** a curva foi persistida com verificação e o TTL de graça passou
- **THEN** o arquivo bruto correspondente pode ser removido
- **THEN** a curva permanece consultável no repositório

#### Scenario: Cache bruto não verificado é preservado
- **WHEN** a persistência falhou ou a curva não existe no repositório
- **THEN** o arquivo bruto não é removido pelo housekeeping

#### Scenario: Retenção do cache bruto inalterada
- **WHEN** o housekeeping do cache bruto é executado
- **THEN** o histórico normalizado permanece inalterado no SQLite
- **THEN** apenas o arquivo bruto verificado expira após o TTL de graça

#### Scenario: Data passada não expira
- **WHEN** uma data anterior à data corrente é lida do repositório
- **THEN** ela SHALL ser considerada válida independentemente da idade

### Requirement: Importação do histórico válido do cache bruto

O sistema SHALL importar para o repositório as entradas válidas e completas do
cache bruto (`rates/*.json`) sem acessar a rede e sem modificar os arquivos.
Entradas legadas, incompletas, vazias ou inválidas SHALL ser tratadas como miss
e não SHALL ser importadas nem apagadas. O histórico SHALL ser reconstruído a
partir do cache bruto quando o repositório estiver vazio ou desatualizado e
existir bruto válido dentro do TTL de graça; após a expiração do bruto, o
repositório permanece a fonte.

#### Scenario: Entradas válidas são importadas
- **WHEN** o repositório está vazio e existem entradas `schema_version` 2 completas no cache
- **THEN** as curvas válidas SHALL ser importadas com origem e `fetched_at` do cache
- **THEN** os arquivos brutos SHALL permanecer inalterados durante a importação

#### Scenario: Entradas legadas não são ressuscitadas
- **WHEN** o cache contém arquivo sem metadados de completude ou com esquema legado
- **THEN** ele SHALL ser tratado como miss, não importado e preservado no disco

#### Scenario: Reconstrução lazy a partir do cache bruto
- **WHEN** o repositório está vazio ou o cache bruto mudou e o bruto está disponível
- **THEN** o histórico SHALL ser reconstruído a partir dos arquivos válidos sem requisição de rede
- **THEN** datas já persistidas que não existem mais no cache bruto SHALL ser preservadas

#### Scenario: Reconstrução não altera o cache
- **WHEN** a reconstrução lazy é executada em modo de leitura
- **THEN** nenhum arquivo de `rates/` SHALL ser criado, alterado ou removido

#### Scenario: Bruto expirado não é recriado nem apaga o histórico
- **WHEN** o cache bruto não existe mais após o TTL e o repositório contém o histórico
- **THEN** a leitura usa o repositório sem acessar a rede
- **THEN** nenhum arquivo de cache é recriado e nenhuma curva é apagada

#### Scenario: Reconstrução lazy não esvazia o repositório
- **WHEN** o cache bruto não tem arquivos válidos para uma data já persistida
- **THEN** a data e seus registros SHALL permanecer no SQLite
