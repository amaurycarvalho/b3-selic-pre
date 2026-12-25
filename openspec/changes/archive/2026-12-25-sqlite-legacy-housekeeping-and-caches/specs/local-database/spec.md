# Spec Delta

## ADDED Requirements

### Requirement: Auditoria de migração de caches legados

O sistema SHALL oferecer um relatório headless e somente leitura da migração
por domínio, com contagens de arquivos/registros importados, já presentes,
pendentes, legados, inválidos e verificados, além do motivo de cada preservação
ou falha. O relatório NÃO SHALL criar, alterar ou remover arquivos, tabelas ou
dados.

#### Scenario: Relatório explica a ausência de datas legadas

- **WHEN** a auditoria encontra um arquivo legado fora do SQLite
- **THEN** o relatório SHALL informar domínio, chave e motivo da não importação
- **THEN** a execução da auditoria NÃO SHALL modificar o banco nem o cache

#### Scenario: Relatório distingue dados normalizados de artefatos ignorados

- **WHEN** o banco contém os dados normalizados e existem artefatos derivados legados no cache
- **THEN** o relatório SHALL distinguir dados persistidos, brutos pendentes e artefatos legados ignorados
- **THEN** cada artefato legado SHALL ter um motivo de preservação ou elegibilidade de limpeza

#### Scenario: Falha de migração é diagnosticável

- **WHEN** uma importação falha por validação, conflito ou persistência
- **THEN** o relatório SHALL expor o motivo da falha e o arquivo preservado
- **THEN** a falha NÃO SHALL ser apresentada como ausência silenciosa de dados

### Requirement: Importação legada idempotente e não destrutiva

A migração de caches legados SHALL validar integralmente cada entrada antes da
transação, importar somente chaves ausentes no SQLite e NÃO SHALL sobrescrever
dados já persistidos. O arquivo bruto SHALL permanecer inalterado em sucesso,
conflito ou falha, e a verificação só SHALL ser registrada após confirmação de
que os registros persistidos correspondem à entrada validada.

#### Scenario: Importação repetida é idempotente

- **WHEN** a migração é executada novamente sem mudança no arquivo legado
- **THEN** nenhuma linha duplicada ou sobrescrita SHALL ser criada
- **THEN** o resultado SHALL indicar que a chave já estava persistida

#### Scenario: Conflito com dado existente preserva o SQLite

- **WHEN** o arquivo legado contém uma data já existente no SQLite com conteúdo diferente
- **THEN** os dados persistidos SHALL permanecer intactos
- **THEN** o conflito SHALL ser registrado no relatório
- **THEN** o arquivo legado NÃO SHALL ser apagado

#### Scenario: Falha de persistência preserva o bruto

- **WHEN** a transação de importação falha após a validação
- **THEN** o banco SHALL reverter a transação
- **THEN** o arquivo bruto SHALL permanecer inalterado
- **THEN** nenhuma verificação SHALL ser registrada

### Requirement: Backfill de verificação de dados já migrados

Quando o SQLite já contiver os dados normalizados e o arquivo bruto ainda
existir com hash compatível com os metadados persistidos, o sistema SHALL
registrar o carimbo de verificação sem reimportar nem modificar o bruto. O
backfill SHALL ser idempotente e NÃO SHALL criar carimbo quando o hash divergir
ou a presença normalizada não estiver confirmada.

#### Scenario: Dados já migrados recebem carimbo de verificação

- **WHEN** um domínio já está persistido com hash compatível e o arquivo bruto ainda existe
- **THEN** o sistema SHALL registrar a verificação com o hash atual do arquivo
- **THEN** os dados normalizados e o arquivo bruto NÃO SHALL ser alterados

#### Scenario: Hash divergente não é verificado

- **WHEN** o arquivo bruto foi modificado em relação aos metadados persistidos
- **THEN** nenhum carimbo SHALL ser gravado
- **THEN** o arquivo SHALL permanecer preservado para reimportação ou diagnóstico

#### Scenario: Backfill não renova carimbo existente

- **WHEN** já existe verificação com o mesmo hash
- **THEN** o instante de verificação original SHALL ser preservado

### Requirement: Housekeeping seguro de artefatos legados

O housekeeping de artefatos legados SHALL operar somente em caminhos
allowlisted, sob lock do domínio, e remover um artefato apenas quando houver
equivalente normalizado verificado no SQLite e o prazo de graça tiver vencido.
Arquivos desconhecidos, symlinks, entradas modificadas, corrompidas ou sem
verificação SHALL ser preservados e reportados; uma execução de simulação NÃO
SHALL remover nada.

#### Scenario: Simulação não modifica o cache

- **WHEN** o housekeeping legado é executado em modo de relatório/simulação
- **THEN** nenhum arquivo SHALL ser removido ou alterado
- **THEN** o relatório SHALL listar o que seria removido e o motivo

#### Scenario: Artefato derivado legado é removido com segurança

- **WHEN** o artefato legado está na allowlist, o equivalente normalizado está verificado e o prazo de graça venceu
- **THEN** o artefato SHALL ser removido sob o lock do domínio
- **THEN** os dados normalizados no SQLite SHALL permanecer intactos

#### Scenario: Arquivo não verificado ou desconhecido é preservado

- **WHEN** um arquivo legado não tem equivalente verificado, tem nome fora da allowlist, é symlink ou foi modificado
- **THEN** ele SHALL permanecer no disco
- **THEN** o motivo SHALL ser registrado sem interromper a limpeza dos demais
