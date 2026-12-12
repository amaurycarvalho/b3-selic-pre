# Contribuindo com o b3-selic-pre

Obrigado por contribuir. Este documento descreve como usuários podem abrir
issues e como desenvolvedores podem enviar pull requests.

Ao participar, siga o [Código de Conduta](CODE_OF_CONDUCT.md).

## Para usuários: abrindo issues

Antes de abrir uma issue, procure uma existente na
[lista de issues](https://github.com/amaurycarvalho/b3-selic-pre/issues).

Ao abrir uma issue, inclua:

- a versão exibida por `b3-selic-pre --version` e a plataforma usada (Linux,
  Windows ou macOS);
- o comando da CLI ou o caminho seguido na interface gráfica;
- os passos para reproduzir o problema;
- o comportamento esperado e o comportamento observado;
- mensagens de erro ou trechos de log relevantes, sem dados sensíveis.

Use as issues para relatar bugs, sugerir melhorias e tirar dúvidas sobre o uso.

## Para desenvolvedores: abrindo pull requests

Toda alteração parte de uma branch e é integrada em `main` por pull request com
**Squash and Merge**. Push direto em `main` é bloqueado e o histórico permanece
linear.

O título da PR vira o commit squash e deve seguir
[Conventional Commits](https://www.conventionalcommits.org/), por exemplo
`feat(ui): adiciona aba` ou `fix(tesouro): corrige status`. O tipo do commit
define a próxima versão [Semantic Versioning](https://semver.org/): breaking
change incrementa major, `feat` incrementa minor e os demais tipos incrementam
patch.

A autoria usa dois trailers distintos:

- `Co-authored-by: Nome <email>` somente para coautores humanos;
- `Assisted-by: <ferramenta-ou-agente>` para ferramentas e agentes de IA.

Exceção: em commits automáticos `chore(release): vX.Y.Z`, o GitHub pode
adicionar `Co-authored-by: github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`.
A validação ignora esse trailer específico apenas nesses commits de release; a
automação continua creditada com `Assisted-by:`.

Valide a mensagem localmente com:

```bash
.venv/bin/python3 -m scripts.check_commit_message --message "feat: minha mudança"
```

### Release

Após o merge em `main`, o workflow de release calcula a versão, atualiza o
`CHANGELOG.md` no formato [Keep a Changelog](https://keepachangelog.com/) e abre
a PR `chore(release): vX.Y.Z`. Quando essa PR é integrada, o CI constrói os
binários, cria a tag `vX.Y.Z` e a branch histórica `release/vX.Y.Z`, e publica a
GitHub Release. Não edite versão ou changelog manualmente.

Detalhes em [ADR-003](docs/adrs/ADR-003.md).
