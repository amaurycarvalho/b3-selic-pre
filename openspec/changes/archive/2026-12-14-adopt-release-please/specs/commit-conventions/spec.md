## MODIFIED Requirements

### Requirement: Exceção para commit automático de release

O commit squash e a PR de release gerados pelo release-please (título padrão, por exemplo `chore(main): release b3-selic-pre vX.Y.Z`) PODEM conter o `Co-authored-by` automático do `github-actions[bot]` e DEVEM ser creditados com `Assisted-by: release-please` no rodapé da PR. A validação SHALL reconhecer esse padrão como release e ignorar apenas esse bot em commits de release; outros bots em `Co-authored-by` continuam proibidos.

#### Scenario: Release commit do release-please com crédito

- **WHEN** a PR de release do release-please é integrada com título `chore(main): release b3-selic-pre v1.5.0` e corpo contendo `Assisted-by: release-please`
- **THEN** a validação de título, corpo e trailers passa

#### Scenario: Release commit com coautor automático

- **WHEN** o commit de release do release-please contém o `Co-authored-by` do `github-actions[bot]` gerado pelo GitHub
- **THEN** a validação de trailers passa

#### Scenario: Commit normal com bot continua rejeitado

- **WHEN** um commit `feat:` contém `Co-authored-by: github-actions[bot] <...>`
- **THEN** a validação falha e orienta o uso de `Assisted-by:`
