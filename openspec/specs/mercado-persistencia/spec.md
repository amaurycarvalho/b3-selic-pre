# mercado-persistencia Specification

## Purpose

Registrar de forma uniforme, em SQLite, séries e observações de mercado e as expectativas Focus, preservando precisão decimal, origem, unidade, histórico e a separação entre data da observação e data de publicação.

## Requirements

### Requirement:### Requirement: Catálogo uniforme de séries de mercado
O sistema SHALL manter um catálogo de séries lógicas com identificador, nome, descrição, unidade, fonte primária, fonte alternativa, periodicidade, regras de interpretação, método e escala, e SHALL rejeitar observações para séries ou fontes não registradas.

#### Scenario: Catálogo cobre as séries consolidadas
- **WHEN** o catálogo é consultado após a inicialização
- **THEN** ele contém `usd_brl`, `dol_front`, `xau_usd`, `gold_brl_g`, `reserves_usd` e `m2` com unidade, periodicidade, fontes e escala definidas

#### Scenario: Série desconhecida é rejeitada
- **WHEN** uma importação referencia uma série ou fonte ausente do catálogo
- **THEN** a gravação é rejeitada com erro explícito

#### Scenario: Escala da série é a do catálogo
- **WHEN** um valor é persistido para uma série
- **THEN** a escala usada é a registrada para aquela série no catálogo

### Requirement:Observações identificadas por série, data e fonte
O sistema SHALL persistir observações com `series_id`, `reference_date`, fonte, unidade, método, valor exato e `fetched_at`, com unicidade por `(series_id, reference_date, fonte)`, preservando todas as fontes de uma mesma data.

#### Scenario: Fontes alternativas preservadas
- **WHEN** duas fontes entregam observações para a mesma série e data
- **THEN** ambas são armazenadas com suas respectivas origens e valores
- **THEN** nenhuma sobrescreve a outra

#### Scenario: Reimportação idempotente
- **WHEN** a mesma observação é importada novamente sem alteração
- **THEN** não há duplicação e o registro permanece único

#### Scenario: Revisão de valor atualiza a observação
- **WHEN** a fonte entrega um novo valor para a mesma série, data e fonte
- **THEN** o valor e o `fetched_at` são atualizados sem criar outra linha

#### Scenario: Ausência não vira zero
- **WHEN** uma fonte não possui observação para uma data
- **THEN** nenhuma observação é criada para aquela data
- **THEN** nenhum valor zero é inventado

### Requirement:Precisão decimal exata na persistência de mercado
Valores de mercado SHALL ser persistidos como decimais exatos na escala da série, sem `float` e sem arredondamento silencioso; valores não finitos, fora da escala ou acima do limite int64 SHALL ser rejeitados antes da gravação.

#### Scenario: Round-trip exato por série
- **WHEN** um valor dentro da escala da série é gravado e lido
- **THEN** o valor recuperado é exatamente igual ao original

#### Scenario: Importação do cache bruto preserva o literal decimal
- **WHEN** um arquivo bruto JSON é importado
- **THEN** os números são lidos como decimais exatos, sem passar por ponto flutuante

#### Scenario: Valor fora da escala é rejeitado
- **WHEN** um valor tem mais casas decimais que a escala da série ou excede o limite
- **THEN** a gravação é rejeitada sem arredondamento

#### Scenario: Valores derivados não são persistidos como observação
- **WHEN** o ouro em R$/g é consultado
- **THEN** o valor é derivado das observações persistidas de XAU/USD e USD/BRL
- **THEN** nenhuma observação de ouro derivado é gravada

### Requirement:Expectativas Focus modeladas separadamente
O sistema SHALL armazenar expectativas Focus separadamente das observações de mercado, com `publication_date`, ano e indicador de referência, estatística (mediana, mínimo, máximo), fonte e `fetched_at`, distinguindo a data de publicação da data de referência.

#### Scenario: Publicação e referência distintas
- **WHEN** uma expectativa Focus é capturada
- **THEN** a data de publicação, o ano de referência, o indicador e a estatística são registrados separadamente

#### Scenario: Última publicação por ano prevalece
- **WHEN** há múltiplas publicações para o mesmo ano e estatística
- **THEN** a consulta de cenário usa a publicação mais recente
- **THEN** o histórico importado permanece preservado

#### Scenario: Legado sem data de publicação
- **WHEN** um documento Focus legado sem data de publicação é importado
- **THEN** a expectativa é registrada com data de publicação desconhecida
- **THEN** nenhuma data de publicação é inferida do horário de extração

#### Scenario: Reimportação Focus é idempotente
- **WHEN** o mesmo documento Focus é importado novamente
- **THEN** não há duplicação de expectativas

### Requirement:Importação incremental a partir do cache bruto
O sistema SHALL importar séries do cache bruto para o repositório sem acessar a rede, preservando históricos existentes, ignorando fontes cujo conteúdo não mudou e reconstruindo o repositório a partir do cache bruto quando vazio ou desatualizado.

#### Scenario: Importação inicial do cache
- **WHEN** o repositório está vazio e há caches brutos de mercado
- **THEN** todas as observações disponíveis são importadas sem requisição de rede
- **THEN** os arquivos brutos não são alterados

#### Scenario: Conteúdo inalterado não reimporta
- **WHEN** o hash do cache bruto de uma fonte coincide com o último importado
- **THEN** a fonte é ignorada sem regravar suas observações

#### Scenario: Conteúdo alterado é importado incrementalmente
- **WHEN** o hash do cache bruto de uma fonte muda
- **THEN** apenas as observações novas ou revisadas daquela fonte são atualizadas
- **THEN** as observações históricas existentes são preservadas

#### Scenario: Leitura somente de cache não modifica nem cria cache bruto
- **WHEN** uma consulta é feita em modo somente cache
- **THEN** nenhum arquivo do cache bruto é criado, alterado ou removido

### Requirement:Consulta via repositório preserva seleção e fallback
Serviços SHALL consultar as séries persistidas por contrato de repositório, preservando as regras de seleção de fonte, derivação e defasagem, sem SQL em `application` ou `domain` e sem converter ausência em zero.

#### Scenario: Câmbio usa fonte primária e alternativa
- **WHEN** há observações de BCB SGS 1 na janela solicitada
- **THEN** a série usa o BCB SGS 1
- **WHEN** não há BCB SGS 1 na janela e há B3
- **THEN** a série usa a B3

#### Scenario: M2 prioriza a fonte primária
- **WHEN** as fontes 27810 e 27842 têm observação na mesma data
- **THEN** a série efetiva usa o valor do 27810
- **WHEN** o 27810 não tem observação em uma data coberta pelo 27842
- **THEN** a série efetiva usa o valor do 27842

#### Scenario: Ouro derivado mantém proveniência
- **WHEN** o ouro é consultado a partir de XAU/USD e USD/BRL persistidos
- **THEN** o método é `derivado` e as fontes de entrada são registradas

#### Scenario: Defasagem é calculada na leitura
- **WHEN** o último valor válido é reutilizado por indisponibilidade de dado mais recente
- **THEN** o ponto é marcado como `cache_defasado` com a idade do dado
- **THEN** nenhuma observação defasada é gravada no repositório

### Requirement:Atomicidade e isolamento de falhas de persistência
A gravação de mercado SHALL ocorrer em transações curtas e atômicas, e uma falha de persistência SHALL ser reportada como erro de persistência, preservar os dados anteriores e o cache bruto, sem rebaixar o resultado da aquisição.

#### Scenario: Falha após aquisição bem-sucedida
- **WHEN** a fonte responde e valida, mas a gravação no repositório falha
- **THEN** o erro é reportado como falha de persistência
- **THEN** o arquivo bruto válido é preservado

#### Scenario: Rollback em falha
- **WHEN** uma gravação falha no meio de uma transação
- **THEN** todas as alterações daquela transação são revertidas
- **THEN** os dados previamente persistidos permanecem intactos

#### Scenario: Concorrência
- **WHEN** múltiplas leituras ocorrem durante uma escrita
- **THEN** as leituras retornam dados consistentes
- **WHEN** dois escritores concorrem
- **THEN** as escritas são serializadas sem corromper o banco

### Requirement: Histórico preservado no repositório

O repositório SHALL preservar todo o histórico normalizado importado, sem
exclusão automática. O cache bruto SHALL permanecer como auditoria e fallback
enquanto dentro do TTL de graça pós-migração (30 dias por padrão; 90 dias para
M2 e snapshots mensais) e PODE ser removido depois de verificado; essa remoção
NÃO SHALL apagar dados normalizados nem alterar a seleção de fontes.

#### Scenario: Dados fora da janela de exibição permanecem
- **WHEN** uma consulta usa uma janela recente
- **THEN** as observações mais antigas continuam armazenadas no repositório

#### Scenario: Retenção do cache bruto inalterada
- **WHEN** o housekeeping do cache bruto é executado
- **THEN** a retenção histórica normalizada permanece inalterada no SQLite
- **THEN** apenas arquivos brutos verificados expiram conforme o TTL de graça (30 dias; 90 dias para M2 e snapshots mensais)

#### Scenario: Remoção do bruto preserva histórico
- **WHEN** um payload bruto de mercado expira e é removido
- **THEN** as observações e expectativas Focus correspondentes continuam no SQLite
- **THEN** a próxima leitura não tenta reconstruir o repositório a partir de um arquivo ausente

### Requirement: Leitura de mercado sem cache bruto expirado

Quando o cache bruto de mercado já não existe por expiração do TTL, o sistema
SHALL consultar as observações e expectativas persistidas no SQLite preservando
seleção de fonte primária/alternativa, derivação do ouro, regra de M2, Focus e
defasagem calculada na leitura, sem converter ausência em zero e sem rede em
modo somente cache.

#### Scenario: Câmbio e ouro sem bruto
- **WHEN** o cache bruto expirou e as séries de câmbio e ouro estão no repositório
- **THEN** a leitura usa as observações persistidas e deriva o ouro na leitura
- **THEN** nenhum arquivo bruto é recriado

#### Scenario: Reservas e M2 sem bruto
- **WHEN** o cache bruto de reservas ou M2 expirou e os dados estão no repositório
- **THEN** a leitura usa o repositório preservando fontes e unidades
- **THEN** nenhuma requisição de rede é feita em modo somente cache

#### Scenario: Fonte ausente não vira zero
- **WHEN** a série persistida não tem observação para uma data
- **THEN** nenhum valor zero é inventado na leitura
