# Design

## Context

Ver `proposal.md` para motivação e `specs/` para os contratos. A aba Tesouro
Direto usa `RepositoryTesouroSeriesProvider` para derivar os snapshots
`estoque`, `demanda` e `fluxo` do repositório SQLite normalizado. O provider é
compartilhado entre as sub-abas pelos serviços montados em `build_tesouro_services`.

Antes desta change, o perfil real do banco local (102.988 vendas, 105.646
resgates, 9.252 linhas de estoque CKAN e 1.773 BTD) mostrava:

- `provider.load()` inicial: ~17,3 s (`read_sales` ~5,8 s, `read_resgates`
  ~6,6 s, construção dos snapshots ~4,4 s).
- `cache_available`/`series_available` disparavam `provider.load()` na thread da
  UI em `TesouroSubTab.on_show`.
- `series_data` para `Apetite` usava o snapshot de `estoque` como referência,
  ancorando a janela em `2026-10` e truncando a exibição em `2026-10-30`, embora
  vendas e recompras chegassem a `2026-12-18`.
- As consultas liam todo o histórico desde 2002/2005 antes de o builder aplicar
  o corte de três anos.
- `from_scaled` e `classificar_familia`/`normalizar_texto` eram chamados
  repetidamente sem cache.

## Goals / Non-Goals

**Goals:**
- Fazer `Apetite do mercado` usar a maior data de vendas/demanda como âncora,
  sem alterar a âncora de estoque/visão geral.
- Eliminar o carregamento pesado da thread da UI na verificação de
  disponibilidade.
- Carregar apenas as origens necessárias por sub-aba, filtrar a consulta pela
  janela de três anos e reutilizar snapshots por hash de origem.
- Reduzir o custo de decodificação decimal e classificação de títulos sem
  alterar exatidão, saídas ou equivalência com os snapshots legados.

**Non-Goals:**
- Alterar schema SQLite, contratos de labels, formatos de saída ou regras
  financeiras.
- Persistir novos snapshots JSON analíticos como fonte paralela.
- Introduzir dependências, cache externo ou novo processo/worker.

## Decisions

### D1. Referência do snapshot pela própria sub-aba
Em `_repository_data`, a referência de data passa a ser
`loaded.snapshots[names[0]]`, preservando a ordem de `_KIND_SOURCES`
(`estoque` para `Estoque` e `Visão geral`; `demanda` para `Apetite`). A opção de
usar o máximo entre todos os snapshots foi rejeitada porque mudaria a âncora da
`Visão geral` para dezembro e geraria gap mensal sem estoque em novembro/dezembro.
Alternativa de calcular a âncora no controller foi rejeitada para manter o
contrato no loader headless e testável.

### D2. Disponibilidade sem leitura pesada
`RepositoryTesouroSeriesProvider.available(names)` consulta apenas
`metadata_all()` e verifica a presença das origens requeridas (`vendas`,
`recompra`, `estoque`, `estoque-btd`). `series_available` usa esse método quando
disponível e mantém fallback para providers fake/legados com `load()`. Assim
`on_show` não executa mais a carga no thread da UI; o worker continua iniciando a
leitura em background.

### D3. Carregamento seletivo e cache por hash
`RepositoryTesouroSeriesProvider.load_for(names)` seleciona apenas os snapshots
pedidos e carrega no máximo uma vez, por chamada, cada origem necessária
(vendas compartilhadas entre demanda e fluxo; recompras apenas para fluxo;
inventário apenas para estoque). Cada snapshot é cacheado em memória pelo hash
das fontes das quais depende (`estoque`: `estoque`+`estoque-btd`; `demanda`:
`vendas`; `fluxo`: `vendas`+`recompra`), então uma mudança de hash invalida só os
snapshots dependentes. `load()` continua carregando todos os snapshots para
compatibilidade e testes de equivalência. A lógica de seleção/janelas foi
separada em `_series_repository_sources.py` para manter complexidade e
manutenibilidade dentro dos limites do quality gate.

### D4. Filtro da janela de três anos na consulta
Quando os metadados das fontes têm `last_data_date` no formato esperado, o
provider calcula o mesmo `cutoff` de três anos dos builders e passa `inicio` aos
métodos do repositório (`read_sales`, `read_redemptions`, `read_inventory_*`).
Para fluxo, usa o máximo entre `vendas` e `recompra`; para vendas usadas por mais
de um snapshot, usa o menor início necessário. Se algum metadado estiver ausente
ou inválido, cai para a leitura sem filtro, preservando equivalência.

### D5. Decodificação e taxonomia mais rápidas
`from_scaled` passa a usar `Decimal(value).scaleb(-scale, context=Context(prec=28))`
após as validações existentes; 28 dígitos cobrem com folga o int64 (≤19 dígitos)
e mantêm exatidão independente do contexto global. `classificar_familia` e
`normalizar_texto` recebem `lru_cache` com limites pequenos (256/1024) por serem
funções puras sobre um conjunto reduzido de títulos. Alternativas rejeitadas:
cachear decimais por valor (baixa taxa de repetição e mais memória) e usar
`float` (proibido para valores financeiros).

## Risks / Trade-offs

- [Metadado `last_data_date` divergente do máximo real] → Se ausente ou em
  formato inesperado, a consulta não é filtrada; os builders reaplicam o corte
  sobre as linhas lidas, e os testes de equivalência cobrem os casos datados.
- [Cache por provider retém snapshots em memória] → O provider já era
  compartilhado e mantinha dados em memória; o cache agora é granular por origem
  e só cresce para snapshots solicitados.
- [Filtro de janela cortar um dia no limite] → O início é calculado pelo mesmo
  `cutoff` usado pelos builders; testes comparam consulta filtrada com leitura
  completa/legada.
- [Cache LRU reter strings/títulos] → Tamanho limitado (256/1024) e funções
  puras, sem estado de negócio.

## Oportunidades adicionais

- **Cache dos registros brutos de vendas no provider durante a sessão**
  (implementado): o provider mantém em memória os registros de vendas indexados
  pelo hash de `vendas` e pela janela (`inicio`), reaproveitando-os quando a
  janela solicitada cabe na já carregada. No perfil real, a troca de
  `Visão geral` para `Apetite` deixou de reler ~27 mil vendas (~1,3 s de ganho);
  a troca completa ficou em ~2,7 s, restrita à leitura de recompras.
- **Reduzir o duplo `sorted` de `read_resgates`** (implementado): a ordenação
  passou a usar um único `sorted` com chave de data decrescente derivada do
  ordinal negativo, preservando a ordem determinística (data desc; tipo, título,
  vencimento, PU, quantidade e valor asc). No perfil real, a etapa de ordenação
  caiu de ~1,19 s para ~0,32 s (~0,87 s de ganho) e `read_redemptions()` ficou
  em ~4,1 s.
- **Avaliar memoização/persistência dos snapshots analíticos** (avaliado, não
  implementado): após as duas otimizações acima, a primeira carga de `Apetite`
  no perfil real ficou em ~4,3 s (antes estimada em ~5,5 s) e a troca a partir
  de `Visão geral` em ~2,7 s. O cache em memória do provider já reutiliza
  snapshots entre sub-abas durante a sessão. Persistir snapshots em SQLite
  exigiria novo schema/migração e invalidação por hash, além de criar fonte
  paralela de dados analíticos; decisão: manter apenas o cache em memória nesta
  change e reavaliar persistência se a primeira carga voltar a ser gargalo.

## Migration Plan

Mudança apenas de código de leitura/cálculo, sem schema ou dados a migrar.
Rollback: reverter os arquivos alterados restaura o comportamento anterior; o
banco e os caches brutos permanecem intactos. Validar com `make lint`,
`make complexity` e `make test` (suíte completa em razão das mudanças
compartilhadas em codec decimal e taxonomia).
