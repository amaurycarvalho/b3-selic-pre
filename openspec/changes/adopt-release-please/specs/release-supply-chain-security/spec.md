## Purpose

Definir os controles de segurança do pipeline de release do `b3-selic-pre`, incluindo fixação de actions por SHA, tokens de menor privilégio via GitHub App, mascaramento de segredos, proteção de branches/tags e eliminação de credenciais e automações de longa duração.

## ADDED Requirements

### Requirement: Actions fixadas por commit SHA

Todas as actions usadas nos workflows de CI e release SHALL ser referenciadas pelo SHA completo de 40 caracteres do commit, com comentário opcional indicando a versão legível; tags mutáveis de versão SHALL NOT ser usadas.

#### Scenario: Action fixada por SHA

- **WHEN** um workflow referencia uma action com `@` seguido de um SHA de 40 caracteres
- **THEN** a revisão do workflow aceita a referência

#### Scenario: Tag mutável rejeitada

- **WHEN** um workflow referencia `googleapis/release-please-action@v4` ou qualquer tag de versão sem SHA
- **THEN** a revisão de segurança rejeita o workflow

### Requirement: GitHub App de escopo mínimo para automação de release

A automação de release SHALL autenticar-se com um GitHub App instalado somente neste repositório, usando installation token de curta duração gerado por action fixada por SHA. O App SHALL ter apenas `Contents: Read and write`, `Pull requests: Read and write` e, se necessário para labels, `Issues: Read and write`; PAT SHALL NOT ser usado no pipeline.

#### Scenario: Token de release gerado pelo App

- **WHEN** o workflow de release-please inicia em `main`
- **THEN** ele gera um installation token do GitHub App para este repositório
- **THEN** o token é usado apenas no passo que cria a PR de release, tag e GitHub Release

#### Scenario: PAT ausente

- **WHEN** o repositório e os workflows são inspecionados
- **THEN** não existe referência a `RELEASE_TOKEN` nem a token pessoal no fluxo de release

### Requirement: Permissões mínimas por workflow e job

Workflows SHALL declarar permissões explícitas no nível do workflow ou do job, começando por `contents: read`. O job de upload de assets SHALL ser o único com `contents: write`; o job de release-please SHALL NOT conceder escrita ao `GITHUB_TOKEN` padrão; credenciais SHALL ser expostas apenas aos passos que precisam delas.

#### Scenario: Release-please sem escrita no GITHUB_TOKEN

- **WHEN** o job de release-please é executado com o token do GitHub App
- **THEN** o `GITHUB_TOKEN` do job permanece com permissão de leitura
- **THEN** apenas o input `token` da action recebe o installation token do App

#### Scenario: Upload de assets com escopo restrito

- **WHEN** o job de upload de binários é executado
- **THEN** somente esse job possui `contents: write` e recebe `GH_TOKEN`
- **THEN** os jobs de build e de release-please não possuem escrita em contents

### Requirement: Remoção de PAT, force-push e auto-merge

O processo de release SHALL NOT usar PAT, force-push, auto-merge ou merge automático de PR de release. A automação SHALL apenas criar/atualizar a PR de release; o merge SHALL ser executado por pessoa revisora autorizada.

#### Scenario: PR de release aguarda merge humano

- **WHEN** o release-please cria ou atualiza a PR de release
- **THEN** nenhum workflow executa `gh pr merge` ou habilita auto-merge
- **THEN** a PR permanece aberta até revisão e merge humanos

#### Scenario: Sem force-push no fluxo de release

- **WHEN** o workflow de release-please é inspecionado
- **THEN** não há comandos `git push --force`, `--force-with-lease` ou equivalentes de automação de branch

### Requirement: Mascaramento de logs e segredos

Segredos e tokens gerados dinamicamente SHALL ser mascarados antes de qualquer uso em log; workflows SHALL NOT ecoar tokens, ativar shell tracing em passos com credenciais, passar tokens como argumento de linha de comando ou embutir tokens em URLs de remote. Tokens derivados dinamicamente SHALL receber `::add-mask::` antes do primeiro uso.

#### Scenario: Token do App não aparece nos logs

- **WHEN** o workflow executa a geração e o uso do installation token do App
- **THEN** o valor do token é mascarado nos logs
- **THEN** nenhum passo imprime o token ou o private key do App

#### Scenario: Token dinâmico explicitamente mascarado

- **WHEN** um passo gera ou transforma um token em shell
- **THEN** o valor é mascarado com `::add-mask::` antes de ser usado ou exposto ao ambiente

### Requirement: Proteção da main com revisão humana e sem bypass

A branch `main` SHALL ter ruleset ativo exigindo pull request, pelo menos uma aprovação de revisor humano, revisão de code owner humano, dispensa de revisões antigas em novo push, aprovação do último push, histórico linear e checks obrigatórios. O ruleset SHALL NOT ter `bypass_actors`, e o auto-merge SHALL estar desabilitado.

#### Scenario: Bot não consegue mergear a própria PR

- **WHEN** a PR de release criada pelo GitHub App está com checks verdes e sem aprovação humana
- **THEN** o merge é bloqueado pela proteção da `main`
- **THEN** apenas uma aprovação de code owner humano libera o merge

#### Scenario: Ruleset legado com bypass removido

- **WHEN** os rulesets da `main` são inspecionados
- **THEN** existe um único ruleset ativo gerenciado pela política do repositório
- **THEN** não existe ruleset com bypass para RepositoryRole ou outro bypass actor

### Requirement: Proteção de tags de release

Tags que correspondem a `v*` SHALL ser protegidas contra atualização e exclusão, e a criação de tags de release SHALL ficar restrita à automação autorizada quando o ruleset permitir.

#### Scenario: Tag de release imutável

- **WHEN** alguém tenta mover ou excluir uma tag `vX.Y.Z` existente
- **THEN** o repositório rejeita a operação

#### Scenario: Build aceita apenas tag de release válida

- **WHEN** o workflow de build é disparado por uma release publicada
- **THEN** ele valida que a tag segue `^v\d+\.\d+\.\d+$` e aponta para um commit alcançável em `main`
- **THEN** uma release ou tag fora desse contrato não gera assets publicados

### Requirement: Documentação e segredos de ambiente

O ID do GitHub App SHALL ser armazenado como variável e a private key como secret do environment `release-automation`, restrito a deploys do branch `main`; o secret antigo de PAT SHALL ser removido do repositório e a PAT correspondente revogada.

#### Scenario: Private key restrita ao environment

- **WHEN** um workflow fora do environment `release-automation` tenta acessar a private key do App
- **THEN** o secret não está disponível

#### Scenario: PAT antiga revogada

- **WHEN** a migração é concluída
- **THEN** o secret `RELEASE_TOKEN` não existe mais no repositório
- **THEN** a PAT anterior foi revogada na conta GitHub
