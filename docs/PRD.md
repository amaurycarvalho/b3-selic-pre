# PRD — b3-selic-pre

## Propósito

Aplicativo desktop (e CLI) para consultar e visualizar a **curva de juros (taxa referencial SELIC Pré)** divulgada pela B3.

## Problema

Pequenos investidores do mercado financeiro brasileiro precisam acompanhar diariamente a estrutura a termo da taxa SELIC (curva Pré). A B3 disponibiliza os dados via portal web, mas não há uma ferramenta dedicada, leve e offline-friendly para consultar, analisar e visualizar evolutivamente essa curva.

## Público-alvo

- Pequenos investidores de renda fixa
- Economistas e pesquisadores

## Funcionalidades

| Prioridade | Funcionalidade          | Descrição                                                                                                          |
| ---------- | ----------------------- | ------------------------------------------------------------------------------------------------------------------ |
| P0         | Consultar taxa por data | Obter a curva SELIC Pré de uma data específica via CLI ou GUI.                                                     |
| P0         | Visualização gráfica    | Gráfico de linhas (dias corridos vs taxa) com curva detalhada e consolidada por ano.                               |
| P0         | Cache em disco          | Dados armazenados em `~/.cache/b3-selic-pre/` com TTL de 6 h para hoje e retenção infinita para datas passadas. |
| P1         | Evolução histórica      | Sobreposição de curvas históricas (padrão 5: 28, 21, 14, 7 e 0 dias) com setas (quiver), com seleção de janela e amostragem sobre o cache local. |
| P1         | Janela e amostragem     | Comboboxes para janela (`30 dias` a `Tudo`) e amostragem (`Semanal`, `Fibonacci`, `Quinzenal`, `Mensal`, `Aleatório` e `Mediana`) sem alterar a carga dos dados. |
| P1         | Painel de análise       | Resumo executivo em linguagem natural com classificação de patamar, inclinação, prêmio de risco e estabilidade.    |
| P1         | Visão 3D                | Superfície 3D da evolução histórica da curva.                                                                      |
| P1         | Vendas do Tesouro Direto | Consultar vendas do Tesouro Direto via CLI e MCP, com filtros, agregação e cache cumulativo.                       |
| P2         | Exportação CSV          | Copiar dados e imagem do gráfico para a área de transferência.                                                     |
| P2         | Evolução do resumo      | Painel comparativo entre curva atual e anterior com classificação de regime (Bear/Bull/ Twist/Estável).            |
| P2         | Atalho no desktop       | Instalação de atalho no menu de aplicações do sistema.                                                             |

## Métricas de sucesso

- Abertura e consulta de uma data em < 2s (com cache quente)
- Zero dependência de serviços externos além da API da B3
- Binário único autossuficiente (PyInstaller) para as 3 plataformas

## Não-escopo (v1)

- Não é um sistema de trading ou análise em tempo real
- Não substitui sistemas profissionais de risco
- GUI, resgates e estoque do Tesouro Direto (changes separadas; vendas já estão disponíveis na CLI e no MCP)
