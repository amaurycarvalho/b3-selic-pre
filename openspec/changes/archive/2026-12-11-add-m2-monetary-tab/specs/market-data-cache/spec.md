# Spec Delta

## MODIFIED Requirements

### Requirement: Housekeeping de três anos

O sistema SHALL remover do cache de mercado os dados brutos e derivados
anteriores à retenção definida para o namespace da fonte, com padrão de três
anos e contagem a partir da maior data disponível. Um namespace PODE declarar
retenção própria, como o `m2` com doze anos.

O hash do pré-cálculo SHALL considerar apenas a janela retida, para que a
remoção de dados expirados não invalide o artefato. Arquivos corrompidos ou fora
do padrão de data NÃO SHALL interromper o housekeeping.

#### Scenario: Dado antigo removido

- **WHEN** um dado tem mais tempo que a retenção do seu namespace em relação à
  maior data disponível
- **THEN** ele SHALL ser removido do cache

#### Scenario: Dado dentro da retenção

- **WHEN** um dado está dentro da retenção do seu namespace
- **THEN** ele SHALL ser preservado

#### Scenario: Namespace com retenção própria

- **WHEN** o namespace `m2` tem retenção de doze anos
- **THEN** um dado de cinco anos SHALL ser preservado
- **THEN** um dado de treze anos SHALL ser removido

#### Scenario: Referência é a maior data

- **WHEN** o housekeeping é executado
- **THEN** o corte SHALL usar a maior data disponível, não o relógio local

#### Scenario: Limpeza não invalida o pré-cálculo

- **WHEN** apenas dados fora da janela retida são removidos
- **THEN** o hash canônico SHALL permanecer igual

#### Scenario: Arquivo corrompido

- **WHEN** um arquivo não segue o padrão de data ou está corrompido
- **THEN** ele SHALL ser ignorado sem interromper a limpeza
