# Spec Delta

## ADDED Requirements

### Requirement: Testes seguem os critérios TRIMS

A suíte de testes SHALL seguir TRIMS: Targeted (um comportamento ou invariante
por teste, sem cobertura especulativa), Reliable (determinística, isolada de
rede, relógio, estado global e sleeps), Informative (nome e asserções explicam
o comportamento e a falha), Maintainable (acoplada apenas a caminhos e contratos
suportados, com fixtures compartilhadas) e Speedy (headless por padrão, rápida
e sem redundância).

#### Scenario: Teste direcionado e informativo

- **WHEN** um teste valida um comportamento de persistência, migração ou apresentação
- **THEN** ele SHALL falhar de forma que identifique o comportamento e o invariante violado
- **THEN** ele NÃO SHALL depender de efeitos colaterais de outro teste

#### Scenario: Teste confiável e rápido

- **WHEN** um teste executa em integração contínua ou máquina local
- **THEN** ele SHALL usar diretório temporário, relógio/fakes determinísticos e nenhuma dependência de rede
- **THEN** ele NÃO SHALL usar sleeps ou asserções de tempo frágeis para sincronização

#### Scenario: Teste sustentável

- **WHEN** um teste cobre um contrato ou caminho de produção
- **THEN** ele SHALL usar os contratos/fixtures compartilhados do projeto
- **THEN** ele NÃO SHALL depender de classes, arquivos ou formatos legados que não fazem parte do caminho suportado ou da migração explicitamente mantida

### Requirement: Housekeeping de testes obsoletos pós-migração

Testes e importações de caminhos legados removidos ou aposentados SHALL ser
removidos ou substituídos por testes de contrato de migração. Testes de
compatibilidade legada SHALL permanecer somente enquanto o formato legado for
suportado e SHALL ser isolados e identificados para revisão periódica.

#### Scenario: Código legado removido leva testes junto

- **WHEN** uma rotina legada sem uso no caminho normal é removida
- **THEN** seus testes e importações órfãs SHALL ser removidos ou reescritos para o contrato vigente
- **THEN** nenhum teste SHALL continuar exercitando apenas código morto

#### Scenario: Migração legada continua coberta

- **WHEN** um formato legado ainda é suportado para bases não migradas
- **THEN** SHALL existir teste focado na preservação, idempotência, conflito e motivo de skipped/falha
- **THEN** esses testes SHALL ser identificados como de migração legada

#### Scenario: Revisão periódica remove compatibilidade vencida

- **WHEN** o suporte a um formato legado é encerrado
- **THEN** o teste de migração correspondente e o código legado associado SHALL ser removidos na mesma mudança
- **THEN** o orçamento de testes de UI e a suíte rápida NÃO SHALL aumentar por causa da remoção
