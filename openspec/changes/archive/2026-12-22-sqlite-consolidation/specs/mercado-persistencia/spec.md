# Spec Delta: mercado-persistencia

## MODIFIED Requirements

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

## ADDED Requirements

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
