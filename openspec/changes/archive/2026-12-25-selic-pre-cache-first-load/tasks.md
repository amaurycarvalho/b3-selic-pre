# Tasks

## 1. Leituras somente-leitura de cache

- [x] 1.1 Estender `DiskCache` com leitura somente-leitura que opcionalmente ignora o TTL e expõe metadados da entrada (timestamp/origem), preservando o comportamento padrão de miss para expirado; verificar com testes em `tests/test_disk_cache.py` cobrindo cache expirado retornado sem remoção, entrada corrompida/incompleta como miss sem mutação e default inalterado.
- [x] 1.2 Adicionar ao cliente/repositório operações somente-leitura de snapshot local (repository-first com fallback para cache bruto) e listagem de datas em cache sem importação lazy, lock ou acesso à rede; verificar com testes em `tests/test_disk_cache.py` e `tests/test_rates_integration.py` provando ausência de criação/alteração de arquivos e de requisições.
- [x] 1.3 Implementar consulta da maior data válida em cache estritamente anterior a uma data de referência, ignorando TTL e a janela de 30 dias; verificar com testes cobrindo mais recente anterior, datas posteriores ignoradas, cache antigo considerado, ausência de data anterior e consulta sem rede/mutação.

## 2. Política headless de carga

- [x] 2.1 Separar helpers de validação em `application` (formato/data futura e janela de download de 30 dias) sem alterar `validate_query_date` usada por CLI/MCP; verificar com testes em `tests/test_application_services.py` e pela suíte existente de CLI/MCP permanecer verde.
- [x] 2.2 Implementar o serviço headless de carga da aba `SELIC Pré` com gateway injetado e resultados estruturados (`CACHED`, `FETCHED`, `OLD_DATE`, `OFFLINE_STALE_CACHE`, `OFFLINE_SUGGESTION`, `OFFLINE_ONLY`), acionando fallback/sugestão somente em `CommunicationError`; verificar com testes headless novos cobrindo data passada com cache inclusive >30 dias, passada sem cache dentro/fora de 30 dias, hoje dentro/fora do TTL, fallback de cache expirado, sugestão e ausência de sugestão.
- [x] 2.3 Implementar builder/presenter headless de mensagens e estado da statusbar (erro de conexão, aviso de cache expirado com data/horário e defasagem, sugestão de data, aviso de data muito antiga e tipos `error`/`warning`); verificar com testes headless sem Tkinter conferindo textos e tipos de mensagem.

## 3. Integração na GUI

- [x] 3.1 Conectar `FetchMixin` ao serviço de carga e ao presenter, removendo `force=True` e aplicando os resultados: cache-first em data passada/hoje, fallback de cache expirado no gráfico com erro+aviso, sugestão sem alterar data/gráfico e manutenção do tratamento atual para erros não relacionados a conexão; verificar com `pytest tests/test_b3_selic_pre_gui.py tests/test_gui_reference_headless.py tests/test_gui_busy.py` e pelos testes headless de política/presenter.
- [x] 3.2 Impedir que a busca histórica automática da evolução sobrescreva a mensagem de fallback de conexão e preservar `last_date`/`data_referencia` ao exibir cache; verificar com testes headless do resultado/presenter e pela suíte existente de evolução.
- [x] 3.3 Verificar manualmente na GUI, quando houver display: (a) data passada com cache além de 30 dias sem rede; (b) data passada sem cache e falha de conexão com e sem sugestão; (c) hoje com cache dentro do TTL; (d) hoje com cache expirado e falha de conexão exibindo cache+aviso no gráfico; (e) hoje sem cache e falha de conexão com e sem sugestão. Registrar o resultado observado.

## 4. Qualidade e regressão

- [x] 4.1 Executar `make lint` e `make complexity` e corrigir quaisquer falhas; verificar saída com código 0.
- [x] 4.2 Executar os testes diretamente relacionados (`tests/test_disk_cache.py`, `tests/test_rates_integration.py`, `tests/test_application_services.py`, `tests/test_selic_pre_load.py`, `tests/test_gui_reference_headless.py`, `tests/test_b3_selic_pre_gui.py`) e a suíte completa `make test` por se tratar de cache/infraestrutura compartilhada; verificar que todos passam sem aumentar o orçamento de testes de UI.
