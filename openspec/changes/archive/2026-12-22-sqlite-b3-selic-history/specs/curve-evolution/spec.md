# Spec Delta

## ADDED Requirements

### Requirement: Evolução histórica e amostragem via repositório local
A evolução histórica SHALL consultar primeiro o repositório local de taxas,
reconstruindo-o lazy a partir do cache bruto válido quando necessário. A janela
de visualização e os estilos de amostragem SHALL operar sobre as datas e curvas
do repositório local, sem requisições de rede, preservando a equivalência da
seleção, os rótulos de legenda e os estados vazios existentes.

#### Scenario: Janela e amostragem leem o repositório local
- **WHEN** o usuário seleciona uma janela (`30 dias` a `Tudo`) e um estilo de amostragem
- **THEN** as datas e curvas SHALL ser selecionadas a partir do repositório local
- **THEN** nenhuma requisição de rede SHALL ser feita

#### Scenario: Datas presentes no repositório não são buscadas novamente
- **WHEN** a janela de evolução inclui datas já persistidas no repositório
- **THEN** essas curvas SHALL ser usadas sem acesso à B3
- **THEN** somente datas ausentes poderão seguir o fluxo de aquisição existente

#### Scenario: Equivalência dos estilos de amostragem
- **WHEN** `Semanal`, `Quinzenal`, `Mensal`, `Fibonacci`, `Aleatório` ou `Mediana` é aplicado sobre o mesmo conjunto de curvas
- **THEN** as datas ou curvas sintéticas selecionadas SHALL ser equivalentes às da seleção anterior
- **THEN** os rótulos de legenda (datas ISO e `Mediana YYYY-MM-DD..YYYY-MM-DD`) SHALL ser preservados

#### Scenario: Janela Tudo usa o histórico persistido
- **WHEN** a janela `Tudo` é selecionada e o repositório contém datas mais antigas que o cache bruto retido
- **THEN** essas datas SHALL estar disponíveis para a seleção no repositório
- **THEN** nenhuma requisição de rede SHALL ser disparada pela seleção

#### Scenario: Sem datas na janela permanece estado vazio
- **WHEN** não há datas válidas na janela selecionada
- **THEN** o resultado SHALL ser vazio, sem exceção e sem requisição de rede
