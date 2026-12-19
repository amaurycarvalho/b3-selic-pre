# Tasks

## 1. Módulo headless de amostragem

- [x] 1.1 Criar módulo puro em `application` para janela (`30/60/90/180/360/Tudo`) e amostragem (`Semanal`, `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório`, `Mediana`) com testes unitários cobrindo filtragem da janela, alvos semanais (0,7,14,21,28), Fibonacci (0,1,2,3,5,8,13,21), proximidade com empate para a data mais antiga e deduplicação.
- [x] 1.2 Implementar amostragem `Aleatório` (`ceil(10%)`, mínimo 1, seed estável por base/janela/datas e base não forçada) e `Mediana` (5 intervalos iguais, mediana por `day252`, média dos dois centrais em quantidade par, rótulo `Mediana inicio..fim`, intervalos vazios omitidos, `Tudo` do cache mais antigo à base) com testes unitários de cada regra.
- [x] 1.3 Verificar que o módulo não importa Tk/matplotlib/rede e que os testes de arquitetura relacionados continuam passando.

## 2. Leitura somente leitura do cache para exibição

- [x] 2.1 Expor leitura das datas e registros de taxas do cache local sem rede e sem escrita (usando `DiskCache.list_entries()` e `get(..., read_only=True)`), com testes garantindo que nenhum arquivo é criado, alterado ou removido durante a seleção.
- [x] 2.2 Conectar a seleção ao fluxo de evolução sem alterar `fetch_historical_rates`, `EVOLUTION_DAYS` ou chamadas à B3, com teste de que mudar janela/amostragem não dispara requisições nem grava cache.
- [x] 2.3 Cobrir o estado vazio/sem datas na janela com teste headless, confirmando que nenhum erro é levantado e que o gráfico recebe o estado vazio.

## 3. Renderizadores para `N` curvas

- [x] 3.1 Generalizar `render_curve_evolution` e `render_detailed_evolution` para `N` curvas, aplicando o gradiente/alpha/linewidth atual às 5 mais recentes e reutilizando os parâmetros da 5ª para curvas mais antigas, com testes para `N = 5` (idêntico ao atual) e `N > 5`.
- [x] 3.2 Generalizar o ciclo das setas de `% 5` para `% N` (preservando `N = 5`), com testes em `N = 5` e `N > 5`; validar também rótulos de legenda ISO e `Mediana YYYY-MM-DD..YYYY-MM-DD`.
- [x] 3.3 Generalizar `render_3d_evolution` para `N` camadas (`Z = 0..N-1`), repetindo a espessura da 5ª nas mais antigas e usando os rótulos das curvas ordenados por índice de camada (incluindo `Mediana`), com testes para `N = 5`, `N > 5` e rótulos sintéticos.

## 4. Controles GUI, view-model e persistência

- [x] 4.1 Adicionar os comboboxes `Janela de visualização dos dados` (default `30 dias`) e `Estilo de amostragem` (default `Semanal`) na linha de opções da aba `SELIC Pré`, desabilitados fora da evolução, com atualização do redraw ao selecionar.
- [x] 4.2 Persistir janela e amostragem em `settings.json` com fallback `30 dias`/`Semanal`, com testes headless de restauração, valor inválido e ausência de rede.
- [x] 4.3 Garantir que a seleção afeta apenas legenda/gráficos de evolução: `copy_data` e análise lateral continuam usando o histórico completo carregado, com teste headless do view-model.
- [x] 4.4 Ajustar/atualizar os testes GUI necessários (marcando `@pytest.mark.ui` quando importarem Tkinter) sem aumentar o budget de `tests/test_ui_test_budget.py`.

## 5. Integração e validação final

- [x] 5.1 Rodar `make lint`, `make complexity` e os testes diretamente relacionados (amostragem, cache, gráficos, view-model/GUI) e corrigir eventuais falhas.
- [x] 5.2 Rodar a suíte completa somente se a mudança tocar contratos compartilhados que justifiquem regressão ampla; caso contrário, registrar aqui o teste manual opcional.

## Workflow follow-up

- Teste manual opcional: abrir a GUI, marcar `Evolução da curva` e alternar janela e amostragem; conferir que `30 dias` + `Semanal` mantém as 5 curvas atuais, que `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório` e `Mediana` alteram apenas legenda/gráficos 2D/3D e que nenhuma requisição de rede é disparada.
- Arquivar a change após revisão e aprovação.
