# Proposal

## Why

A aba `SELIC Pré` força atualmente uma busca na B3 em toda atualização
(`force=True`) e limpa o gráfico em caso de erro de conexão. Isso desperdiça
dados já locais, impede o uso offline mesmo quando há cache disponível e não
oferece alternativa quando a B3 falha. A carga deve priorizar o cache local,
baixar somente o necessário e usar o cache como fallback ou sugestão em falha de
conexão.

## What Changes

- A carga da aba `SELIC Pré` passa a ser cache-first:
  - data passada com cache exibe o cache sem rede, mesmo além de 30 dias;
  - data de hoje usa o cache somente dentro do TTL;
  - data de hoje fora do TTL ou sem cache tenta o download.
- O limite de 30 dias deixa de ser uma validação prévia e passa a valer apenas
  para a decisão de tentar baixar uma data passada sem cache. Formato inválido e
  data futura continuam rejeitados.
- Em falha de conexão (`CommunicationError`):
  - data passada sem cache: sugere a data em cache mais recente estritamente
    anterior à data de referência; sem nenhuma, exibe apenas o erro de conexão;
  - data de hoje com cache expirado: exibe o cache no gráfico junto com a
    mensagem de erro de conexão e o aviso de exibição do cache existente;
  - data de hoje sem cache: sugere a data em cache mais recente anterior a hoje;
    sem nenhuma, exibe apenas o erro de conexão.
- Adiciona leitura somente-leitura de cache expirado (ignorando TTL) para o
  fallback de hoje, sem apagar, alterar ou criar arquivos de cache.
- Sugestões não alteram a data selecionada nem exibem o gráfico da alternativa;
  o usuário seleciona manualmente.
- Erros que não sejam de conexão mantêm o tratamento atual.
- A GUI deixa de ter refresh forçado; o `--no-cache` da CLI permanece inalterado.

## Capabilities

### New Capabilities

- Nenhuma.

### Modified Capabilities

- `disk-cache`: leitura cache-first para exibição, leitura somente-leitura de
  cache expirado da data corrente, exibição de cache passado além da janela de
  30 dias e consulta da data em cache mais recente anterior à data de
  referência.
- `app-tabs`: fluxo de carga da aba `SELIC Pré` com cache-first, limite de
  download de 30 dias, fallback de cache e sugestão de data em falha de conexão,
  incluindo as mensagens correspondentes na barra de status.

## Impact

- GUI: `presentation/gui/fetch.py` e suporte da aba `SELIC Pré`, com a decisão
  de carga extraída para módulo headless testável.
- Cache/infraestrutura: leitura somente-leitura sem TTL efetiva e consulta de
  datas em cache além do TTL; cliente de taxas e leitura repository-first.
- Testes: cenários headless da política de carga e do cache, além dos testes de
  integração de taxas e da aba `SELIC Pré`.
- Sem mudança no comportamento da CLI (`--no-cache` permanece como está).
