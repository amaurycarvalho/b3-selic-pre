# Persistência local (SQLite)

Visão geral da fundação de persistência local do `b3-selic-pre`. Esta etapa
fornece a base SQLite (conexão, transações, migrações, backup, codec decimal,
segurança, limites, diagnóstico e fábrica), sem migrar ainda os domínios
existentes. A aquisição, analytics, GUI e CLI continuam usando os caches atuais
em arquivo até as fases seguintes.

## Estrutura de diretórios

O caminho deriva exclusivamente de `data_base()` em
`src/b3_selic_pre/infrastructure/xdg.py`, com a mesma política por plataforma do
cache:

| Plataforma | `data_base()` padrão | Banco |
| --- | --- | --- |
| Linux | `$XDG_DATA_HOME` ou `~/.local/share` | `<data_base>/b3-selic-pre/database/b3-selic-pre.db` |
| Windows | `%LOCALAPPDATA%` ou `~/AppData/Local` | `<data_base>\b3-selic-pre\database\b3-selic-pre.db` |
| macOS | `~/Library/Application Support` | `<data_base>/b3-selic-pre/database/b3-selic-pre.db` |

Diretórios relacionados:

```text
<data_base>/b3-selic-pre/
  database/
    b3-selic-pre.db          # banco SQLite principal
    backups/                 # backups via Connection.backup()
<XDG_CACHE_HOME>/b3-selic-pre/
  rates/                     # cache bruto/das taxas da B3
  tesouro/                   # CSV e metadados brutos do Tesouro
  market/                    # cache bruto e pré-cálculos de mercado
  calendar/                  # feriados por ano
```

## O que fica no SQLite e o que permanece em arquivos

- **SQLite**: dados normalizados e derivados das futuras fases (Tesouro,
  mercado, SELIC Pré e calendário), schema versionado e metadados relacionais.
  Nesta change nenhum domínio ainda é migrado e o registro padrão de migrações
  é vazio; o banco é criado de forma lazy na primeira operação que precisar de
  persistência.
- **Arquivos**: os caches brutos originais permanecem fora do banco em
  `$XDG_CACHE_HOME/b3-selic-pre/`, assim como settings em
  `~/.config/b3-selic-pre/settings.json` e logs. Nenhum arquivo bruto é
  armazenado dentro do SQLite; uma falha de persistência não apaga um cache
  bruto válido.
- **Conexão**: `Database(path=...)` aceita override explícito apenas para testes;
  em produção o caminho deriva somente de `data_base()`. Arquivos SQLite de
  terceiros não são anexados à conexão principal (`SQLITE_LIMIT_ATTACHED=0`).

## Conexão, transação e concorrência

`src/b3_selic_pre/infrastructure/persistence/database.py` é o único módulo que
chama `sqlite3.connect`. Cada unidade de trabalho abre uma conexão própria,
configurada antes de qualquer SQL:

- `PRAGMA foreign_keys = ON`
- `PRAGMA trusted_schema = OFF`
- `PRAGMA journal_mode = WAL` (aplicado na inicialização e verificado na
  abertura; a troca para WAL tolera concorrência na primeira inicialização)
- `PRAGMA busy_timeout = 5000` (configurável internamente; padrão 5000 ms)

As opções defensivas e os limites também são aplicados em toda conexão,
incluindo conexões auxiliares de backup, integridade, migração e teste.

Transações são explícitas e curtas (`transaction.py`): `BEGIN IMMEDIATE`,
commit no sucesso e rollback em qualquer falha. A conexão é fechada ao final da
unidade de trabalho e nunca permanece em transação durante download ou
processamento externo. O `ActionLock` existente continua guardando a orquestração
de aquisição, na ordem `ActionLock` → transação curta → liberar transação →
liberar lock. Leitores concorrentes usam WAL; escritores são serializados e erros
`SQLITE_BUSY`/operacionais são mapeados para `PersistenceError` e
`PersistenceBusyError`, distintos de `CommunicationError`.

## Migrações versionadas

`src/b3_selic_pre/infrastructure/persistence/migrations.py` usa
`PRAGMA user_version` como versão do schema, com registro ordenado append-only
(`Migration(version, statements, description, destructive)`). Somente migrações
pendentes são aplicadas, em ordem, dentro de uma transação:

- Falha em qualquer instrução reverte a transação e preserva a versão anterior
  (`PersistenceMigrationError`).
- Migrações marcadas com `destructive=True` não rodam automaticamente.
- A inicialização é idempotente e suporta GUI e CLI concorrentes sem estado
  parcialmente migrado.

## Backup, restauração e recuperação

A integridade é verificada com `PRAGMA integrity_check`
(`infrastructure/persistence/integrity.py`). Banco corrompido ou incompatível
gera erro explícito (`PersistenceCorruptionError`) com o caminho do arquivo e
nunca é descartado silenciosamente.

O backup usa `Connection.backup()` em `infrastructure/persistence/backup.py`
(nunca cópia simples do arquivo ativo em WAL) e é salvo por padrão em
`<data_base>/b3-selic-pre/database/backups/`. A restauração valida o backup com
`integrity_check`, preserva a versão atual em `<banco>.pre-restore` e restaura
pela mesma API de backup.

Procedimento pela API Python:

```bash
# Gerar um backup consistente (pode ser executado com o banco em uso em WAL)
python -c "from b3_selic_pre.infrastructure.persistence.database import Database; \
from b3_selic_pre.infrastructure.persistence.backup import backup_database; \
print(backup_database(Database()))"

# Validar e restaurar um backup (idealmente com a aplicação fechada)
python -c "from b3_selic_pre.infrastructure.persistence.database import Database; \
from b3_selic_pre.infrastructure.persistence.backup import restore_backup; \
print(restore_backup('/caminho/do/backup.db', Database()))"
```

Recuperação:

1. **A partir de backup**: valide o arquivo escolhido e execute
   `restore_backup(backup_path, Database())`; o arquivo atual fica preservado
   como `b3-selic-pre.db.pre-restore`.
2. **A partir de arquivos brutos**: feche a aplicação, mova o banco corrompido
   (sem apagá-lo) para outro nome e deixe a inicialização lazy criar um banco
   novo. Os caches brutos em `$XDG_CACHE_HOME/b3-selic-pre/` continuam
   disponíveis para repopular os dados nas fases de migração.
3. Nunca descarte o banco corrompido antes de copiar o arquivo e registrar o
   erro; a aplicação não faz descarte automático.

## Representação decimal e escalas

`src/b3_selic_pre/infrastructure/persistence/decimal_codec.py` centraliza a
conversão decimal, sem `float` e sem arredondamento silencioso:

- `to_scaled` / `from_scaled`: `Decimal` ↔ `INTEGER` escalado por `10**scale`
  (padrão), com validação de finitude, escala, limite int64 e preservação de
  nulo.
- `to_text` / `from_text`: `Decimal` ↔ `TEXT` canônico em ponto fixo, para
  precisão variável.
- `to_hybrid` / `from_hybrid`: par `scaled` + `original` consistente, reservado
  a `b3_selic_rates.rate`.
- `REAL` fica restrito a derivados explicitamente aproximados
  (percentuais/gráficos e projeções estatísticas), nunca a valores financeiros.

Política de arredondamento: `ROUNDING_POLICY = "reject"`. Valores com mais casas
que a escala são rejeitados com `DecimalCodecError`; arredondamento só ocorre
por chamada explícita a `quantize_explicit(value, scale, rounding=...)`.
Em SQL, filtre/ordene/agrupe sobre o `INTEGER` escalado e evite `AVG()` (que
retorna `REAL`): use `SUM` inteiro e divisão `Decimal` no Python.

Registro de escalas por campo (`FIELD_SCALE_REGISTRY`) e por série para a futura
`market_series` (`MARKET_SERIES_SCALES`):

| Campo/série | Escala (casas decimais) |
| --- | --- |
| `tesouro.venda.pu` | 2 |
| `tesouro.venda.quantidade` | 2 |
| `tesouro.venda.valor` | 2 |
| `tesouro.resgate.pu` | 2 |
| `tesouro.resgate.quantidade` | 2 |
| `tesouro.resgate.valor` | 2 |
| `tesouro.estoque.pu` | 2 |
| `tesouro.estoque.quantidade` | 2 |
| `tesouro.estoque.valor_estoque` | 2 |
| `b3_selic_rates.rate` | 2 (híbrido escalado + original) |
| `market_series` / `usd_brl` | 4 |
| `market_series` / `gold_brl_g` | 4 |
| `market_series` / `reserves_usd` | 2 |
| `market_series` / `m2` | 2 |

Escala ausente, desconhecida ou inválida é rejeitada por `scale_for(...)` e
`validate_scale(...)`. Antes da DDL de cada fase futura, as escalas serão
confirmadas por profiling read-only dos arquivos brutos.

## Limites e segurança

Toda conexão desliga o carregamento de extensões
(`enable_load_extension(False)` e `SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION`
desligado), aplica com sondagem por opção as DBCONFIG suportadas (`DEFENSIVE`,
`TRUSTED_SCHEMA`, `ENABLE_LOAD_EXTENSION`) e os PRAGMAs `trusted_schema=OFF` e
`foreign_keys=ON`. Opções indisponíveis na versão efetiva do SQLite são
registradas no diagnóstico sem impedir a execução.

Limites aplicados via `setlimit` e registrados pelo valor efetivo de `getlimit`:

| Nome | Constante SQLite | Limite |
| --- | --- | --- |
| `SQL_LENGTH` | `SQLITE_LIMIT_SQL_LENGTH` | 1 MB (1.000.000) |
| `LENGTH` | `SQLITE_LIMIT_LENGTH` | 10 MB (10.000.000) |
| `COLUMN` | `SQLITE_LIMIT_COLUMN` | 200 |
| `EXPR_DEPTH` | `SQLITE_LIMIT_EXPR_DEPTH` | 100 |
| `COMPOUND_SELECT` | `SQLITE_LIMIT_COMPOUND_SELECT` | 50 |
| `ATTACHED` | `SQLITE_LIMIT_ATTACHED` | 0 |
| `TRIGGER_DEPTH` | `SQLITE_LIMIT_TRIGGER_DEPTH` | 50 |

Consultas usam parâmetros para valores variáveis; nomes dinâmicos de tabelas,
colunas e ordenações passam por allowlist explícita (`validate_identifier`). Não
há entrada em GUI, CLI, MCP ou configuração que permita executar SQL arbitrário.
Guardas estáticas em `tests/test_architecture.py` proíbem `sqlite3` em
`application`, `sqlite3.connect` fora de `persistence/database.py`,
`enable_load_extension(True)` e SQL dinâmico na persistência fora da allowlist
de migrações.

Validação de entradas externas antes da persistência:

- Parser do Tesouro: rejeita `Decimal` não finito, fora da escala (2 casas) ou
  acima do limite int64 escalado, além de payload acima de 10 MB e mais de
  100.000 linhas.
- Parser da B3: valida formato/tamanho de `rate` (até 32 caracteres), rejeita
  payload acima de 1 MB e mais de 10.000 linhas/registros.
- Entrada malformada é rejeitada antes de gravar; os arquivos brutos originais
  permanecem fora do banco.

## Diagnóstico

O diagnóstico headless fica em
`src/b3_selic_pre/infrastructure/persistence/diagnostics.py` e é exposto pela
CLI, sempre em JSON e sem aceitar SQL arbitrário:

```bash
b3-selic-pre diagnostico
b3-selic-pre diagnostico-sqlite   # alias
```

A saída inclui `sqlite_version` (`sqlite3.sqlite_version`),
`python_version` (`sys.version`), `options` (disponibilidade e aplicação das
DBCONFIG e PRAGMAs), `limits` (valores efetivos de `getlimit`),
`limit_targets`, `limits_status` e `extensions` (estado do carregamento de
extensões). O diagnóstico não bloqueia a execução por divergência de versão,
não depende de caminhos de desenvolvimento e usa uma conexão em memória (não cria
o banco de produção).

## Portas, repositórios e fábrica

Serviços de aplicação acessam dados persistidos por contratos `Protocol` em
`src/b3_selic_pre/application/<domínio>/ports.py` (`TesouroRepository`,
`MarketRepository`, `ReservesRepository`, `M2Repository` e o já existente
`HolidayRepository`). Implementações pertencem a
`infrastructure/persistence/repositories/`; nenhum SQL vive em
`application`/`domain`.

`PersistenceFactory` em `infrastructure/persistence/factory.py` fornece:

- `database`: criação lazy e migração no primeiro acesso;
- injeção de repositórios por `repositories=...`,
  `register_repository(name, repo)` e `repository(name)`;
- `migrations=...` opcional para compor a inicialização em testes.

As fábricas existentes (`build_calendar_services`, `build_market_services`,
`build_reserves_services`, `build_m2_services`) continuam funcionando sem
argumentos extras e aceitam `repository=...` para injeção pelas fases futuras.
O MCP continua recebendo serviços já montados pelos composition roots.

## Fora de escopo e limitações

- Sem endurecimento de permissões de arquivo (`chmod`/ACL); o risco residual em
  ambientes multiusuário com `umask` permissivo é assumido.
- Sem testes executando o binário PyInstaller; o SQLite empacotado pode variar
  por SO/build e o diagnóstico registra capacidade/limites efetivos.
- Sem migração de dados de domínio, remoção de caches derivados, schema
  definitivo das fases 2–5, migrações destrutivas automáticas, ORM, novas
  dependências ou atualização/recompilação do SQLite.
