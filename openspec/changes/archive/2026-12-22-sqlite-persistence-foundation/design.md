# Design

## Context

- Clean Architecture de 4 camadas (`domain`, `application`, `infrastructure`,
  `presentation`) imposta por `tests/test_architecture.py`. Não existe camada
  `analytics`: resumo/evolução vivem em `application/analyze` e agregações em
  `application/tesouro`.
- Persistência atual: caches de arquivo sob `$XDG_CACHE_HOME/b3-selic-pre/`
  (`rates/`, `tesouro/`, `market/`, `calendar/`), settings em
  `~/.config/b3-selic-pre/settings.json`, coordenação por `ActionLock` por
  domínio. `xdg.py` só expõe `cache_base()` e ramifica por Linux/Windows/macOS.
- Precedente de porta/injeção: `application/calendar/ports.py`
  (`HolidayRepository`) injetado em `CalendarService`; fábricas em
  `infrastructure/<domain>/factory.py` são os seams de composição; composition
  roots reais são `presentation/cli.py` e `presentation/gui/launch.py` (o MCP
  recebe tudo montado de `cli.py`).
- Erros de contrato hoje: apenas `CommunicationError` em
  `application/errors.py`.
- Ambiente verificado: Python 3.12.3, SQLite 3.45.1; `setconfig/getconfig`,
  `setlimit/getlimit`, `enable_load_extension` e `backup` disponíveis;
  `DEFENSIVE`, `TRUSTED_SCHEMA` e `ENABLE_LOAD_EXTENSION` funcionais. O
  PyInstaller empacota o SQLite do runner, então a versão efetiva varia por
  SO/build e precisa ser sondada em runtime.

Ver `proposal.md` para motivação e `specs/` para os contratos de comportamento.

## Goals / Non-Goals

**Goals:**
- Fundação de persistência local em SQLite funcional e testada, sem mudar o
  comportamento funcional de aquisição, analytics, GUI ou CLI.
- Conexão centralizada, transações explícitas, concorrência segura, migrações
  versionadas, backup e verificação de integridade.
- Estratégia decimal centralizada e exata, com escala documentada por campo.
- Superfície de ataque reduzida: extensões desligadas, opções defensivas,
  limites, SQL parametrizado, validação de entrada e diagnóstico.
- Contrato de repositório pronto para as fases 2–5.

**Non-Goals:**
- Endurecimento de permissões de arquivo (`chmod`/ACL).
- Testes executando o binário PyInstaller.
- Migrar Tesouro, mercado, SELIC Pré ou calendário; remover caches derivados;
  criar o schema definitivo das fases 2–5.
- Migrações destrutivas automáticas, ORM, dependências novas, atualizar ou
  recompilar o SQLite, interface de administração do banco.

## Decisions

### D1. Estrutura e fronteira de camadas
- Portas em `application/<domain>/ports.py` (`Protocol` + DTOs); implementações
  em `infrastructure/persistence/repositories/`; infraestrutura comum em
  `infrastructure/persistence/` (`database`, `migrations`, `transaction`,
  `backup`, `integrity`, `decimal_codec`, `diagnostics`).
- Persistência centralizada (e não um repositório dentro de cada pacote de
  domínio) porque há um único arquivo `.db` com uma única cadeia de migrações e
  uma única política de conexão. Alternativa rejeitada: espalhar schema e
  migrações por `infrastructure/market|calendar|...`.
- Injeção pelas fábricas `build_*_services` existentes, montadas nos
  composition roots; MCP continua recebendo serviços prontos.
- Guardas estáticas em `tests/test_architecture.py`: `sqlite3` proibido em
  `application`; `sqlite3.connect` só em `persistence/database.py`;
  `enable_load_extension(True)` proibido; construção dinâmica de SQL proibida na
  persistência fora de DDL de migração allowlistada.

### D2. Localização e configuração de caminho
- Adicionar `data_base()` em `xdg.py` espelhando `cache_base()`: Linux
  `$XDG_DATA_HOME`/`~/.local/share`, Windows `%LOCALAPPDATA%`, macOS
  `~/Library/Application Support`.
- Banco em `<data_base>/b3-selic-pre/database/b3-selic-pre.db`; backups em
  `.../database/backups/`. Caches brutos permanecem em `cache_base()`.
- `Database(path=...)` aceita override apenas para testes; em produção o caminho
  deriva exclusivamente de `data_base()`, sem entrada externa. Alternativa
  rejeitada: XDG literal em todo SO (inconsistente com `xdg.py`).

### D3. Conexão, transação e concorrência
- Um único ponto abre conexões (`sqlite3.connect`), aplicando em cada conexão:
  `foreign_keys=ON`, `busy_timeout=5000`, `trusted_schema=OFF`, configuração
  defensiva e limites, antes de qualquer SQL; `WAL` na inicialização.
- Conexão por unidade de trabalho (context manager), sem compartilhar conexão
  entre threads; transações explícitas com commit/rollback.
- `ActionLock` existente continua guardando aquisição + escrita do bruto +
  importação. Regra de ordem: adquirir `ActionLock` → abrir transação curta →
  liberar transação → liberar `ActionLock`. Nunca transação aberta durante
  download/parse e nunca adquirir lock dentro de transação.
- `SQLITE_BUSY` e erros operacionais mapeados para erro de persistência
  explícito. Alternativas rejeitadas: substituir `ActionLock` por
  `BEGIN IMMEDIATE` (não protege aquisição/bruto); conexão global longa
  (compartilhamento entre threads e transações longas).

### D4. Migrações
- `PRAGMA user_version` como versão; registro ordenado append-only; aplicação
  transacional; falha rejeita e preserva a versão anterior; migração destrutiva
  marcada e nunca automática.
- Inicialização lazy por processo com DDL idempotente/transacional; suporta
  GUI+CLI concorrentes. Alternativas rejeitadas: tabela própria de versões
  (desnecessária frente a `user_version`); ferramenta externa/ORM (sem novas
  dependências).

### D5. Integridade, backup e recuperação
- `PRAGMA integrity_check` pela conexão centralizada.
- Backup com `Connection.backup()` para conexão criada pela infraestrutura
  (nunca cópia do `.db` ativo em WAL). Restauração documentada: validar o
  backup, restaurar via API de backup sob lock/offline e preservar a versão
  anterior. Banco corrompido/incompatível gera erro explícito com caminho de
  recuperação, sem descarte silencioso.

### D6. Representação decimal
- Módulo central `decimal_codec`: conversão `Decimal ↔ INTEGER escalado`,
  `Decimal ↔ TEXT canônico`, validação de escala/limite int64/finitude,
  nulidade explícita, sem `float` e sem arredondamento silencioso; `Decimal(str)`
  ou string original.
- Padrão `INTEGER` escalado; `TEXT` para precisão variável; `REAL` apenas para
  derivados explicitamente aproximados (percentuais/gráficos, projeções
  estatísticas); híbrido (`scaled` + `original`) somente onde o literal é usado
  funcionalmente — caso previsto de `b3_selic_rates.rate` na fase 4 por causa de
  `formatting.py` e `mcp_services.py` (`taxa_texto`). Como o cache bruto já
  preserva os literais, não se usa híbrido nos demais domínios.
- Escala por campo, nunca global; registro de escalas documentado;
  `market_series.scale` para escala por série. Antes da DDL de cada fase, um
  profiling read-only dos arquivos brutos mede casas decimais, faixa, negativos
  e nulos.
- Cálculos financeiros em Python com `Decimal`; cálculos estatísticos/forecast
  existentes permanecem em `float` para não alterar resultados. Em SQL: filtrar,
  ordenar e agrupar sobre `INTEGER` escalado; evitar `AVG()` (retorna `REAL`),
  usando `SUM` inteiro e divisão `Decimal` no Python.
- Alternativas rejeitadas: `TEXT` para tudo (sem ordenação/índice numérico);
  `REAL` para financeiro (inexato); `BLOB` (complexidade sem ganho); híbrido
  geral (redundância com o bruto).

### D7. Redução da superfície de ataque
- Extensões: `enable_load_extension(False)` + `setconfig(ENABLE_LOAD_EXTENSION,
  False)`; nenhuma API exposta habilita extensões.
- Defensivas: `setconfig(DEFENSIVE, True)`, `setconfig(TRUSTED_SCHEMA, False)`,
  `PRAGMA trusted_schema=OFF`, `PRAGMA foreign_keys=ON`, aplicadas com sondagem
  por opção; indisponíveis registradas no diagnóstico sem bloquear.
- Limites iniciais via `setlimit` (validar contra consultas/dados reais antes de
  fixar): SQL 1 MB, LENGTH 10 MB, COLUMN 200, EXPR_DEPTH 100, COMPOUND_SELECT 50,
  ATTACHED 0, TRIGGER_DEPTH 50. `ATTACHED=0` é seguro (não há `ATTACH`; backup e
  `integrity_check` não usam `ATTACH`). Limites efetivos reportados no
  diagnóstico.
- SQL Injection: valores sempre por parâmetros; nomes dinâmicos só por allowlist
  explícita em código; nada de SQL arbitrário em GUI/CLI/MCP/config; guarda
  estática descrita em D1.
- Validação de entradas: corrigir lacunas atuais — `_parse_decimal` do Tesouro
  deve rejeitar não finito/escala/limites; `parse_csv` da B3 deve validar
  formato/tamanho de `rate`; parsers devem impor tetos de payload/linhas antes de
  interpretar; malformados rejeitados antes de persistir. Arquivos brutos fora do
  banco; arquivo SQLite de terceiro nunca aberto na conexão principal.
- Diagnóstico headless (versão efetiva do SQLite via `sqlite_version` e do Python
  via `sys.version`, disponibilidade/aplicação de DBCONFIG, limites efetivos,
  estado de extensões) exposto por comando CLI, sem bloquear por versão.
- Fora desta change: `chmod`/ACL de arquivos e testes no binário PyInstaller.
  Alternativas rejeitadas: recompilar SQLite sem extensões ou atualizar a
  biblioteca (fora de escopo).

### D8. Separação de erros
- Adicionar `PersistenceError` em `application/errors.py`, distinto de
  `CommunicationError`, para que falha de banco não seja reportada como falha de
  fonte nem apague cache bruto válido. Alternativa rejeitada: reutilizar
  `CommunicationError` (mistura semânticas de falha).

## Risks / Trade-offs

- [SQLite do build PyInstaller difere do ambiente de dev] → diagnóstico sonda
  disponibilidade em runtime; sem bloqueio por versão; limitação documentada.
- [Escalas definidas antes de ver dados reais] → profiling read-only obrigatório
  antes da DDL de cada fase; valores fora da escala são rejeitados.
- [Trocar cálculos de mercado para Decimal mudaria resultados] → manter `float`
  nas projeções/estatística existentes; `REAL` justificado para derivados;
  equivalência comparada nas fases seguintes.
- [Duas camadas de concorrência (`ActionLock` + SQLite)] → regra de ordem
  explícita, transações curtas e testes de leitores/escritores concorrentes.
- [Banco único acopla versões de schema entre domínios] → cadeia append-only,
  repositórios por domínio, sem migração destrutiva automática.
- [Sem endurecimento de permissões de arquivo] → risco residual em ambiente
  multiusuário com `umask` permissivo; limitação assumida/documentada.
- [Sem teste no binário PyInstaller] → divergências de runtime só aparecem no
  diagnóstico em produção; limitação assumida/documentada.
- [`ATTACHED=0` e limites apertados] → validar com as consultas/migrações reais
  antes de habilitar; manter limites ajustáveis internamente e reportados.

## Migration Plan

- Change aditiva de fundação; nenhum dado é migrado nesta etapa. Se o banco for
  criado numa máquina sem domínios migrados, ele só contém o schema base e não
  afeta os caches atuais.
- Implementar em ordem: `data_base`/configuração → conexão/transação → migrações
  → backup/integridade → codec decimal → segurança/limites → diagnóstico/CLI →
  portas e guardas estáticas → testes.
- Rollback: remover os módulos novos e os ajustes de guarda; o cache bruto e os
  arquivos de configuração permanecem intactos. Nas fases seguintes a adoção será
  por troca de adaptador via fábrica, sem dual-write permanente.
- Validação: `make lint`, `make complexity` e suíte completa (muda código
  compartilhado: `xdg.py`, `application/errors.py`, `presentation/cli.py`,
  contrato de arquitetura), segundo `architecture-governance`.

## Open Questions

- Escalas exatas por campo das fases 2–5 serão fixadas após o profiling dos
  arquivos brutos existentes; não alteram a fundação desta change.
