# Tasks

## 1. Schema, auditoria e hardening da migração

- [x] 1.1 Adicionar migração 5 não destrutiva com tabela de auditoria de migração, tabela de payload derivado e suporte à origem legada de taxas; verificar com testes de migração, rollback e preservação de linhas existentes
- [x] 1.2 Implementar relatório headless somente leitura de auditoria de migração por domínio (importados, presentes, pendentes, legados, inválidos, verificados e motivos); verificar com testes de relatório sem mutação para cache legado, inválido, conflitante e falho
- [x] 1.3 Endurecer a importação legada com pré-validação, escrita transacional, detecção de conflito, verificação pós-escrita e preservação do bruto; verificar com testes de importação repetida, conflito e falha de persistência
- [x] 1.4 Implementar backfill idempotente de carimbos de verificação para dados já persistidos com hash compatível (incluindo Tesouro), preservando carimbos existentes; verificar com testes de hash compatível, divergente e repetição
- [x] 1.5 Atualizar `docs/misc/persistence.md` e `docs/misc/datasources.md` com o relatório de auditoria, o hardening e o backfill de verificação; verificar que a documentação descreve os comandos e critérios implementados

## 2. Migração legada e leitura segura de taxas

- [x] 2.1 Implementar adaptador de migração para cache de taxas v1 (validação estrutural, normalização de literais, origem `LegacyCache`, somente datas ausentes, arquivo preservado e auditoria); verificar com testes de fixture v1 válida, malformada, conflitante e já persistida
- [x] 2.2 Impedir que leituras e buscas normais do `DiskCache` apaguem entradas legadas, encaminhando-as ao caminho de migração; verificar com testes de preservação e ausência de mutação em leitura
- [x] 2.3 Atualizar os testes de importação/housekeeping de taxas para o novo contrato (legado válido importado e preservado; legado inválido miss e preservado; v2 continua prevalecendo); verificar com os testes direcionados de taxas e cache em disco
- [x] 2.4 Documentar em `docs/misc/datasources.md`/`docs/misc/persistence.md` a política de taxas legadas e a não remoção automática; verificar que a política documentada corresponde aos testes

## 3. Cache derivado de mercado em SQLite e retirada de artefatos legados

- [x] 3.1 Implementar leitura/escrita transacional do cache derivado de mercado no SQLite com chave por estado normalizado, validação de schema/checksum e retenção de três anos; verificar com testes de roundtrip, payload corrompido, invalidação e retenção
- [x] 3.2 Trocar a assinatura/chave do payload de mercado para o estado normalizado do repositório (`market_import_state`, parâmetros e schema) e usar o cache SQLite no controller; verificar com testes de reuso após expiração do bruto, invalidação por parâmetro/schema e recálculo em miss
- [x] 3.3 Remover a escrita e a dependência de chave de `ouro_derivado` do refresh normal, derivando o ouro das séries persistidas e mantendo fallback somente leitura para base não migrada; verificar com testes de refresh sem criar arquivo legado e de leitura de base legada
- [x] 3.4 Ajustar frescor e início incremental de Reservas/M2 para consultar o SQLite primeiro quando a série estiver persistida, mantendo o snapshot bruto como aquisição/auditoria; verificar com testes de atualização após expiração do bruto
- [x] 3.5 Implementar housekeeping seguro dos artefatos legados allowlisted (`market/derived`, `market/reservas/precomputed`, `market/m2/precomputed`, `tesouro/analytics`, `market/precomputed` antigo e `ouro_derivado`) com dry-run, lock, verificação no SQLite e preservação de symlinks/desconhecidos/corrompidos; verificar com testes de simulação, remoção verificada e preservação
- [x] 3.6 Atualizar `docs/misc/persistence.md` e `docs/misc/datasources.md` com o cache derivado em SQLite, a remoção do acoplamento ao bruto e a política de limpeza legada; verificar que o benchmark/decisão documentado corresponde ao implementado

## 4. Retirada de rotinas mortas e housekeeping de testes (TRIMS)

- [x] 4.1 Remover `HolidayCache`/housekeeping antigo de calendário, housekeepings sem uso de reservas/M2 e a implementação em arquivo substituída do pré-cálculo de mercado, mantendo apenas compatibilidade de migração/fallback necessária; verificar com busca de imports e testes direcionados
- [x] 4.2 Aplicar TRIMS na suíte: remover imports/testes órfãos, reescrever testes do pré-cálculo de mercado para SQLite, substituir o teste de exclusão de legado por preservação/migração e isolar testes de migração legada com marcador próprio; verificar com `make lint`, testes direcionados e checagem do marcador em `pyproject.toml`
- [x] 4.3 Revisar e remover testes/duplicações que cobrem apenas caminhos legados aposentados, mantendo os testes de contrato de migração enquanto o formato for suportado; verificar com revisão da lista de testes e suíte completa
- [x] 4.4 Atualizar a documentação de contribuição/testes com os critérios TRIMS e o marcador de migração legada; verificar que os critérios e comandos documentados executam como escritos

## 5. Verificação integrada

- [x] 5.1 Executar auditoria e migração em cópia temporária do banco/cache local, sem alterar os dados originais, e confirmar importação das 64 datas legadas de taxas, motivos reportados, backfill de carimbos do Tesouro e elegibilidade dos artefatos legados; verificar o relatório gerado
- [x] 5.2 Executar `make lint`, `make complexity`, os testes direcionados de persistência/migração/cache e a suíte completa; verificar que tudo passa e que o orçamento de testes de UI não aumentou

## Workflow follow-up

- Arquivar a change após implementação e revisão aprovadas, sincronizando os deltas de spec.
- Atualizar a documentação final e verificar o resultado arquivado.
