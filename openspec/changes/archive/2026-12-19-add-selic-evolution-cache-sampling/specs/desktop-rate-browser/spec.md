# Spec Delta

## ADDED Requirements

### Requirement: Evolution display window and sampling controls

A aba `SELIC Pré` SHALL exibir dois comboboxes para controlar a quantidade de curvas exibidas na legenda e nos gráficos de evolução: `Janela de visualização dos dados` com opções `30 dias` (default), `60 dias`, `90 dias`, `180 dias`, `360 dias` e `Tudo`; e `Estilo de amostragem` com opções `Semanal` (default), `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório` e `Mediana`. As seleções SHALL ser persistidas em `settings.json`, com fallback `30 dias` / `Semanal`.

#### Scenario: Valores padrão dos comboboxes
- **WHEN** a aba `SELIC Pré` é aberta sem preferências salvas
- **THEN** o combobox de janela mostra `30 dias`
- **AND** o combobox de amostragem mostra `Semanal`

#### Scenario: Preferências persistidas
- **WHEN** o usuário altera a janela ou a amostragem e fecha a aplicação
- **THEN** as escolhas são restauradas na próxima abertura
- **WHEN** o valor salvo é inválido ou ausente
- **THEN** o sistema usa `30 dias` / `Semanal`

#### Scenario: Combos só afetam legenda e gráficos
- **WHEN** o usuário altera a janela ou a amostragem com a evolução ativa
- **THEN** a legenda e os gráficos de evolução 2D e 3D são redesenhados com o novo subconjunto
- **THEN** a cópia de dados e a análise lateral continuam usando o histórico completo carregado
- **THEN** nenhuma requisição de rede é feita

### Requirement: Cache-only sampling does not change data loading

Os comboboxes de janela e amostragem SHALL operar somente sobre datas já presentes no cache local de taxas, em modo somente leitura e limitadas à data-base da evolução. O processo de carga e atualização das fontes externas SHALL permanecer inalterado, incluindo a busca das mesmas 5 datas resolvidas de hoje e as regras de TTL e cache existentes.

#### Scenario: Carga inalterada após mudar a amostragem
- **WHEN** o usuário seleciona `60 dias` ou `Mediana`
- **THEN** o sistema não busca nem grava novas datas na B3 por causa dessa seleção
- **THEN** o fluxo de evolução continua carregando as 5 datas atuais quando necessário

#### Scenario: Leitura somente de cache
- **WHEN** a seleção precisa montar o subconjunto de curvas
- **THEN** o sistema lê apenas entradas válidas do cache
- **THEN** o sistema não cria, corrige ou remove arquivos de cache durante a leitura

#### Scenario: Cache vazio ou sem datas na janela
- **WHEN** não há datas em cache válidas dentro da janela selecionada
- **THEN** o gráfico mostra o estado vazio sem levantar exceção
- **THEN** nenhuma requisição de rede é disparada pela seleção
