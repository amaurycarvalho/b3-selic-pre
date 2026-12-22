# Spec Delta

## ADDED Requirements

### Requirement: Consulta e evolução da GUI via repositório local
A aba SELIC Pré SHALL consultar o repositório local de taxas antes de recorrer
à rede, usando backfill lazy do cache bruto válido quando necessário. A consulta
de uma data, a carga da evolução e a amostragem SHALL preservar os estados de
carregamento, erro, vazio, os rótulos de origem e o comportamento de TTL já
existentes, evitando requisições desnecessárias.

#### Scenario: Data disponível localmente evita requisição
- **WHEN** a data consultada está no repositório local e o fluxo não exige atualização forçada
- **THEN** a curva SHALL ser carregada do repositório sem chamada à B3
- **THEN** a indicação de origem de cache SHALL ser exibida

#### Scenario: Data disponível apenas no cache bruto
- **WHEN** a data não está no repositório e existe entrada válida no cache bruto
- **THEN** a curva SHALL ser disponibilizada a partir do cache bruto, com importação lazy, sem chamada à B3

#### Scenario: Carga de evolução busca somente ausentes
- **WHEN** a evolução é solicitada e parte das datas da janela já está no repositório
- **THEN** as datas presentes SHALL ser usadas localmente
- **THEN** somente as datas ausentes SHALL ser buscadas na B3, mantendo o isolamento de falhas por data e o progresso

#### Scenario: Troca de janela ou amostragem não acessa a rede
- **WHEN** o usuário altera a janela ou o estilo de amostragem com a evolução ativa
- **THEN** a legenda e os gráficos SHALL ser redesenhados a partir do repositório local
- **THEN** o cache bruto e o repositório não SHALL ser alterados por essa troca

#### Scenario: Estados de erro e vazio preservados
- **WHEN** uma data continua indisponível após retries e fallback ou não há dados na janela
- **THEN** a mensagem de erro, as datas indisponíveis e o estado vazio SHALL permanecer como no comportamento atual
