# Tasks

## 1. Domínio e núcleo da aplicação

- [x] 1.1 Criar `domain/m2.py` com ativo, fontes primária/fallback, unidade, método e o dataclass de indicadores; verificar com teste unitário de constantes.
- [x] 1.2 Criar `application/m2/config.py` com janelas (`6m`, `1a`, `3a`, `5a`, `10a`), padrão `1a`, retenção de 12 anos, sobreposição mensal e TTL de 7 dias; verificar com testes de `meses_janela` e `from_mapping`.
- [x] 1.3 Implementar `application/m2/parsing.py` para parsear o payload SGS em `MarketQuote` com origem correta; verificar com fixtures de 27810 e 27842.
- [x] 1.4 Implementar `application/m2/series.py` com merge por data (primária vence, fallback preenche), janela, retenção de 12 anos, hash canônico, `incremental_start` mensal e `normalize_base100`; verificar com testes de precedência, lacuna, janela, hash e base 100.
- [x] 1.5 Implementar `application/m2/indicators.py` (nível em R$ trilhões, YoY, MoM, acumulado da janela) e `payloads.py`; verificar com testes de cálculo, histórico insuficiente e determinismo.

## 2. Infraestrutura e cache

- [x] 2.1 Criar adapter BCB para 27810 e 27842 reutilizando `BcbSgsClient`; verificar com teste de URL/código e parse.
- [x] 2.2 Generalizar `infrastructure/market/raw_snapshot.py` para receber ativo/unidade/método/fonte por parâmetro, preservando os defaults de reservas; verificar que os testes de reservas continuam passando.
- [x] 2.3 Criar `infrastructure/m2/factory.py` com `MarketRawCache` e `MarketPrecomputeCache` no namespace `m2`; verificar com teste de construção e injeção de fakes.
- [x] 2.4 Implementar housekeeping do snapshot `m2` com retenção de 12 anos, contando a partir da maior data; verificar com teste de corte em 12 anos e corrupção.
- [x] 2.5 Implementar TTL de 7 dias para o mês corrente e imutabilidade de meses fechados; verificar com testes de frescor e de mês fechado.

## 3. Controller headless

- [x] 3.1 Implementar `M2TabController` com `load_cache_only` (offline) e leitura do pré-cálculo por hash; verificar com teste de primeira abertura sem rede.
- [x] 3.2 Implementar `refresh` com busca incremental, sobreposição de 1 mês, merge primária/fallback e persistência; verificar com teste de atualização incremental e de falha da primária.
- [x] 3.3 Integrar pré-cálculo invalidado por hash e housekeeping; verificar com testes de matriz inalterada, matriz alterada e falha preservando artefato.

## 4. Apresentação headless

- [x] 4.1 Implementar `presentation/m2_view_model.py` (janela, status, base 100, YoY secundária); verificar com testes de opções e status.
- [x] 4.2 Implementar `presentation/m2_chart_data.py` e `presentation/charts_m2.py` (nível em R$ trilhões, YoY, base 100); verificar com testes de dados de gráfico e renderização sem exceção.
- [x] 4.3 Escrever o texto orientativo da aba; verificar com teste de conteúdo mínimo.

## 5. GUI e shell

- [x] 5.1 Implementar `presentation/gui/monetario_tab.py` no padrão de `ReservesSubTab` (combobox, checkbox base 100, Atualizar, statusbar); verificar manualmente a interação e com teste `@pytest.mark.ui` dentro do budget.
- [x] 5.2 Registrar a aba `Monetário` entre `Câmbio e Reserva` e `Feriados` no shell, com construção lazy e sem rede; verificar com testes de ordem, lazy e cache-only.
- [x] 5.3 Ligar `M2Services` em `presentation/gui/dependencies.py`; verificar que a aplicação inicia com e sem serviços injetados.

## 6. Integração e validação

- [x] 6.1 Rodar `make lint`, `make complexity` e os testes de M2, reservas e arquitetura; corrigir falhas.
- [x] 6.2 Rodar `openspec validate add-m2-monetary-tab --strict`; corrigir avisos.

## 7. Hover pela posição X

- [x] 7.1 Estender `presentation/charts_hover.py` com modo de hover por eixo X e compartilhamento entre eixos `twinx`; verificar com teste de atributos de registro e distância X.
- [x] 7.2 Ligar o hover por X em `presentation/charts_m2.py`, exibindo M2 e YoY 12m no tooltip; verificar com teste headless de que os dois eixos compartilham os pontos e o modo.
- [x] 7.3 Rodar `make lint`, `make complexity`, os testes de M2 e `openspec validate add-m2-monetary-tab --strict`; corrigir falhas.

## Workflow follow-up

- Revisar o diff e abrir o pull request conforme o fluxo de squash merge.
- Arquivar a change após o merge e a validação dos specs.
