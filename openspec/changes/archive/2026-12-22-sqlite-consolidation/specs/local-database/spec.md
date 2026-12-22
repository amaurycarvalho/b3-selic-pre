# Spec Delta: local-database

## MODIFIED Requirements

### Requirement: Verificação de integridade, backup e recuperação

O sistema SHALL verificar integridade com `PRAGMA integrity_check`, gerar backups
pela API de backup do SQLite (não por cópia simples do arquivo ativo) e, diante
de banco corrompido ou incompatível, apresentar erro explícito com recuperação
por backup ou arquivos brutos, sem descartar o banco silenciosamente.

#### Scenario: Corrupção é detectada
- **WHEN** a verificação de integridade encontra um banco corrompido
- **THEN** o sistema reporta o problema explicitamente e não descarta o arquivo

#### Scenario: Backup consistente com WAL ativo
- **WHEN** um backup é gerado com o banco em uso e em modo WAL
- **THEN** o backup representa um estado consistente do banco

#### Scenario: Restauração a partir de backup
- **WHEN** o banco é restaurado a partir de um backup válido
- **THEN** os dados e o schema correspondem ao estado do backup

#### Scenario: Backup cobre todos os domínios migrados
- **WHEN** o backup é gerado após todo o Tesouro, mercado, Focus, taxas SELIC Pré e feriados estarem persistidos
- **THEN** a restauração preserva os dados e metadados desses domínios
- **THEN** a versão de schema do backup é compatível com a aplicação

#### Scenario: Recuperação após expiração do cache bruto
- **WHEN** o cache bruto de um domínio já expirou e o banco precisa ser recuperado
- **THEN** a recuperação usa um backup válido do SQLite
- **THEN** o sistema informa explicitamente que a reconstrução pelos arquivos brutos não está disponível

## ADDED Requirements

### Requirement: Retenção por domínio e housekeeping de dados brutos migrados

O sistema SHALL distinguir dados persistentes normalizados no SQLite, artefatos
derivados reconstruíveis e arquivos brutos de aquisição. O histórico normalizado
SHALL permanecer sem exclusão automática, exceto por regra explícita do domínio
(como a janela de anos do calendário). Arquivos brutos já persistidos SHALL ser
mantidos por um TTL de graça após a persistência verificada: 30 dias por padrão
e 90 dias para M2 e snapshots mensais, configurável por domínio.

#### Scenario: Histórico normalizado permanece
- **WHEN** uma consulta usa uma janela recente
- **THEN** os registros antigos continuam armazenados no SQLite
- **THEN** a remoção do arquivo bruto não remove esses registros

#### Scenario: Bruto verificado expira após o TTL
- **WHEN** o arquivo bruto foi importado com sucesso, o hash e as linhas conferem e o TTL de graça passou
- **THEN** o arquivo bruto pode ser removido pelo housekeeping do domínio
- **THEN** o domínio continua respondendo pelo SQLite

#### Scenario: M2 e snapshots mensais têm TTL maior
- **WHEN** o arquivo bruto pertence ao domínio M2 ou a um snapshot mensal
- **THEN** o TTL de graça é de 90 dias
- **THEN** arquivos dentro dessa janela são preservados

#### Scenario: Importação não verificada preserva o bruto
- **WHEN** a persistência falhou, está pendente ou o hash/contagem diverge
- **THEN** o arquivo bruto correspondente não é removido

#### Scenario: Limpeza concorrente ou somente leitura não apaga
- **WHEN** uma limpeza ocorre com outro processo usando o domínio ou durante leitura somente cache
- **THEN** a limpeza respeita o lock do domínio
- **THEN** leituras somente cache não removem, renomeiam nem alteram arquivos

#### Scenario: Arquivo modificado ou desconhecido é ignorado
- **WHEN** um arquivo bruto foi modificado após a verificação, está corrompido ou não segue o padrão
- **THEN** ele é ignorado pela limpeza
- **THEN** as demais remoções não são interrompidas

#### Scenario: Repositório opera sem o bruto expirado
- **WHEN** o arquivo bruto não existe mais porque expirou
- **THEN** as leituras do domínio usam o SQLite como fonte
- **THEN** o repositório não é tratado como vazio nem esvaziado

#### Scenario: Política documentada
- **WHEN** a política de retenção é consultada na documentação
- **THEN** ela diferencia dados persistentes, derivados reconstruíveis, cache temporário e brutos com TTL de auditoria/recuperação

### Requirement: Índices orientados a consultas reais

O sistema SHALL criar índices apenas para consultas efetivamente usadas e cuja
medição demonstre benefício. Antes de criar índices, as consultas com filtros
opcionais SHALL usar variantes estáticas que permitam ao SQLite aproveitar
faixas de índice, sem predicados que anulem o range scan. Consultas de último
registro SHALL limitar o resultado no banco em vez de carregar o histórico
completo.

#### Scenario: Filtro de período usa faixa de índice
- **WHEN** uma consulta filtra por série/título e intervalo de datas
- **THEN** o plano do SQLite usa busca por faixa no índice aplicável
- **THEN** linhas fora do intervalo não são transferidas para a aplicação

#### Scenario: Último registro sem histórico completo
- **WHEN** o sistema lê a observação mais recente de uma série
- **THEN** a consulta retorna apenas o registro mais recente
- **THEN** o histórico completo da série não é carregado

#### Scenario: Índice somente após medição
- **WHEN** uma consulta quente é medida antes e depois de um índice candidato
- **THEN** o índice é adicionado em nova migração append-only somente se o ganho for comprovado e o custo de escrita aceitável
- **THEN** a decisão e a medição ficam documentadas

#### Scenario: Consulta sem consumidor real não ganha índice
- **WHEN** uma consulta por prazo existe apenas como contrato ou teste sem uso de produção
- **THEN** nenhum índice especulativo é criado para ela

### Requirement: Consultas de leitura eficientes

O sistema SHALL evitar trabalho repetido nas leituras: assinaturas do cache bruto
não SHALL percorrer todos os arquivos a cada leitura quando nada mudou e a
construção de payloads SHALL evitar roundtrips e conexões desnecessárias quando
a medição indicar custo relevante.

#### Scenario: Assinatura do cache reutilizada
- **WHEN** o cache bruto não muda entre duas leituras
- **THEN** o sistema não recalcula a assinatura percorrendo todos os arquivos em cada leitura
- **THEN** alterações reais no bruto continuam detectadas

#### Scenario: Leitura repository-first evita parse redundante
- **WHEN** o dado bruto já está persistido com o mesmo hash e o repositório contém os registros
- **THEN** a leitura usa o SQLite sem parsear novamente o CSV/JSON bruto
- **THEN** o resultado é equivalente ao caminho anterior

#### Scenario: Medição antes de otimizar
- **WHEN** uma otimização de consulta ou payload é proposta
- **THEN** existe medição antes e depois com dados representativos
- **THEN** a alteração não muda regras financeiras nem formatos observáveis
