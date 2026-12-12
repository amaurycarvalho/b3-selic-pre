# Spec Delta

## MODIFIED Requirements

### Requirement: Abas de nível superior

A janela principal SHALL exibir um `ttk.Notebook` de nível superior com as abas
`SELIC Pré`, `Tesouro Direto`, `Câmbio e Reserva`, `Monetário`, `Feriados` e
`Sobre`, nesta ordem.

`SELIC Pré` SHALL ser a aba padrão. A antiga janela separada de Tesouro Direto
NÃO SHALL existir.

#### Scenario: Abas são exibidas

- **WHEN** a janela principal é aberta
- **THEN** as abas `SELIC Pré`, `Tesouro Direto`, `Câmbio e Reserva`,
  `Monetário`, `Feriados` e `Sobre` SHALL estar visíveis
- **THEN** `SELIC Pré` SHALL estar selecionada

#### Scenario: Sem janela separada

- **WHEN** o usuário acessa o Tesouro Direto
- **THEN** o conteúdo SHALL aparecer na aba da janela principal
- **THEN** nenhum `Toplevel` de Tesouro Direto SHALL ser criado

## ADDED Requirements

### Requirement: Aba Monetário

A janela principal SHALL registrar a aba top-level `Monetário` entre
`Câmbio e Reserva` e `Feriados`. A aba SHALL ser construída apenas na primeira
vez que ficar visível, ler apenas o cache local na construção e preservar seu
estado ao alternar de aba.

#### Scenario: Aba na ordem correta

- **WHEN** a janela principal é aberta
- **THEN** `Monetário` SHALL aparecer entre `Câmbio e Reserva` e `Feriados`

#### Scenario: Aba oculta no startup

- **WHEN** a aplicação inicia
- **THEN** a aba `Monetário` NÃO SHALL ser construída

#### Scenario: Primeira exibição sem rede

- **WHEN** o usuário seleciona `Monetário` pela primeira vez
- **THEN** a aba SHALL ser construída
- **THEN** ela SHALL ler apenas o cache local
- **THEN** nenhuma requisição de rede SHALL ser iniciada

#### Scenario: Segunda exibição reutiliza

- **WHEN** o usuário retorna a uma aba `Monetário` já construída
- **THEN** ela NÃO SHALL ser construída novamente
- **THEN** o estado anterior SHALL ser preservado
