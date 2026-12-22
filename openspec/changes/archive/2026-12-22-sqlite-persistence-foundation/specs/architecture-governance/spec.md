# Spec Delta

## ADDED Requirements

### Requirement: Acesso ao SQLite encapsulado na infraestrutura de persistência
A camada `application` SHALL NOT importar `sqlite3`. Somente o módulo de
infraestrutura de persistência responsável pelas conexões SHALL chamar
`sqlite3.connect`; os demais módulos SHALL obter conexões ou repositórios por
meio da infraestrutura de persistência.

#### Scenario: Application importa sqlite3
- **WHEN** um módulo de `application` importa `sqlite3`
- **THEN** o teste de guarda de arquitetura falha

#### Scenario: sqlite3.connect fora da persistência
- **WHEN** qualquer módulo fora do módulo central de conexões chama `sqlite3.connect`
- **THEN** o teste de guarda falha indicando o módulo infrator

#### Scenario: Composition root usa repositório
- **WHEN** um composition root precisa de persistência
- **THEN** ele obtém repositórios ou a fábrica de persistência, sem abrir conexão diretamente

### Requirement: Proibição de extensões e de SQL dinâmico não allowlistado
Nenhum módulo SHALL chamar `enable_load_extension(True)` nem montar comandos SQL
dinamicamente com entrada externa, concatenação ou interpolação; construção
dinâmica de SQL SHALL ser permitida apenas em DDL estático de migrações
previamente allowlistado.

#### Scenario: Habilitação de extensão
- **WHEN** um módulo chama `enable_load_extension(True)`
- **THEN** o teste de guarda falha

#### Scenario: SQL dinâmico fora da allowlist
- **WHEN** um repositório monta SQL por f-string, concatenação ou formatação fora da allowlist
- **THEN** o teste de guarda falha

#### Scenario: DDL de migração allowlistado
- **WHEN** uma migração usa DDL estático previamente allowlistado
- **THEN** o teste de guarda passa
