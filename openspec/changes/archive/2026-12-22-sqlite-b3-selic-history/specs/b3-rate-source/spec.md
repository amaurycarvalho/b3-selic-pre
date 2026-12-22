# Spec Delta

## ADDED Requirements

### Requirement: Persistência dos registros validados
Após adquirir e validar completamente uma data por `GetList` ou
`GetDownloadFile`, o sistema SHALL gravar o cache bruto e persistir a curva no
repositório local em uma transação por data, sem alterar seleção de fonte,
fallback, paginação, retry ou completude. Resultados vazios, parciais ou
inválidos SHALL NOT ser persistidos nem sobrescrever dados válidos, e falha de
persistência SHALL ser distinta de falha de comunicação.

#### Scenario: Aquisição completa persiste origem e curva
- **WHEN** uma data é adquirida e passa na validação de completude
- **THEN** o cache bruto SHALL ser gravado e a curva SHALL ser persistida no repositório com a origem efetiva e `fetched_at`

#### Scenario: Fallback registra a fonte efetiva
- **WHEN** uma data passada usa o fallback `GetList` após esgotar o `GetDownloadFile`
- **THEN** a origem registrada na persistência SHALL ser `GetList`

#### Scenario: Resultado vazio ou parcial não persiste
- **WHEN** a fonte retorna vazio, coleção incompleta, CSV malformado ou esquema inválido
- **THEN** nenhum registro SHALL ser persistido e a curva válida anterior SHALL permanecer intacta

#### Scenario: Refresh forçado só atualiza com resultado válido
- **WHEN** o chamador usa `force=True` e obtém uma curva completa
- **THEN** o cache bruto e o repositório SHALL ser atualizados
- **WHEN** o refresh forçado falha, fica vazio ou parcial
- **THEN** o cache e a curva válidos anteriores SHALL ser preservados

#### Scenario: Falha de persistência não rebaixa a aquisição
- **WHEN** a aquisição e a gravação do cache bruto têm sucesso, mas a persistência no repositório falha
- **THEN** o erro SHALL ser reportado como falha de persistência, distinta de comunicação
- **THEN** o cache bruto e o resultado adquirido SHALL permanecer utilizáveis

### Requirement: Rótulos de origem preservados
O sistema SHALL preservar a indicação de origem exibida em GUI, CLI e MCP ao
adotar leitura repository-first: `API B3` para `GetList`, `Arquivo oficial B3`
para `GetDownloadFile`, `Histórico B3` para busca histórica e a indicação de
cache quando os dados vierem do repositório local ou do cache bruto.

#### Scenario: Origem da aquisição mantém rótulo
- **WHEN** a curva é adquirida por `GetList` ou `GetDownloadFile`
- **THEN** a indicação exibida SHALL ser `API B3` ou `Arquivo oficial B3`, respectivamente

#### Scenario: Leitura local mantém semântica de cache
- **WHEN** a curva ou a evolução é servida pelo repositório local sem acesso à B3
- **THEN** a indicação de cache SHALL ser preservada nos mesmos fluxos que antes liam o cache bruto
- **THEN** nenhuma requisição de rede SHALL ser disparada por essa leitura
