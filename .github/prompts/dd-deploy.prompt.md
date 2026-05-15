---
mode: 'agent'
description: 'Aplica artefatos Datadog (dashboard/monitor/SLO) via API com curl. Credenciais SEMPRE de variável de ambiente. Terraform como opção B.'
tools: ['codebase', 'search', 'editFiles', 'runCommands']
---

# /dd-deploy — Aplicar artefatos no Datadog

## Etapa 0 — Verificação de segurança (não-negociável)

Antes de qualquer coisa, verifique e oriente:

1. **`DD_API_KEY` e `DD_APP_KEY` NÃO podem estar em arquivo
   versionado.** Faça `git grep -iE 'DD_(API|APP)_KEY\s*=\s*["a-z0-9]'`
   e `git grep -iE 'dd[_-]?api[_-]?key.*[a-f0-9]{32}'`. Se achar
   algo, **pare** e oriente:
   - Rotacionar a chave imediatamente no Datadog UI.
   - Remover do histórico (`git filter-repo` ou
    `bfg-repo-cleaner`).
   - Adicionar padrão ao `.gitignore`.
2. **As chaves devem estar em variável de ambiente** do shell do
   usuário ou de runner CI. Nunca passadas como argumento de comando
   (vai pro histórico).
3. **O script `api-import.sh` se recusa a rodar** se
   `DD_API_KEY`/`DD_APP_KEY` não estiverem exportadas. Mostre ao
   usuário como exportar:

```bash
# Opção 1: shell local (sessão atual)
export DD_SITE="datadoghq.com"
export DD_API_KEY="..."
export DD_APP_KEY="..."

# Opção 2: secret manager / cofre (mais seguro)
export DD_API_KEY="$(op read 'op://Engineering/Datadog/api-key')"            # 1Password CLI
export DD_API_KEY="$(aws secretsmanager get-secret-value \
  --secret-id datadog/api-key --query SecretString --output text)"           # AWS Secrets Manager
export DD_API_KEY="$(security find-generic-password -s 'dd-api-key' -w)"     # macOS Keychain
export DD_API_KEY="$(pass show datadog/api-key)"                             # pass (Linux)

# Opção 3: direnv (.envrc — adicionar `.envrc` ao .gitignore)
echo 'export DD_API_KEY="$(op read op://Engineering/Datadog/api-key)"' >> .envrc
direnv allow
```

**Nunca** sugira `.env` versionado, nem `--header "DD-API-KEY: xxxxx"`
inline no comando.

## Etapa 1 — Identificar artefatos

Pergunte (ou descubra varrendo o repo):

- Quais arquivos vão ser aplicados? (dashboards, monitors, SLOs)
- Em qual diretório estão? Convenção sugerida:
  `infra/datadog/dashboards/`, `infra/datadog/monitors/`,
  `infra/datadog/slos/`.
- Qual ambiente alvo? (prod / staging / dev) — a tag `env:` dentro
  do JSON já está correta?

## Etapa 2 — Confirmar método

Default desta skill é **(a)**. Só pergunte se houver decisão registrada
diferente em `CONTEXT.md` ou se o usuário pediu explicitamente outra.

- (a) **`api-import.sh`** com `DD_API_KEY` exportada (default — bash
  puro, idempotente, sem dependência adicional)
- (b) **Terraform** (`terraform/datadog/`) — só se o time já versiona
  recursos Datadog em TF
- (c) **Workflow GitHub Actions** — para automatizar `apply` em PRs
  para `main`

Confirme o `DD_SITE` (`datadoghq.com`, `.eu`, `us3`, `us5`, `ap1`)
da memória.

## Etapa 3 — Deploy via `api-import.sh` (Opção A — default)

Mostre o conjunto de comandos finais (sem chaves visíveis):

```bash
# Pré-condição: DD_API_KEY, DD_APP_KEY e DD_SITE exportadas no shell
[ -n "${DD_API_KEY:-}" ] && [ -n "${DD_APP_KEY:-}" ] && echo "credenciais OK" || \
  { echo "Exporte DD_API_KEY e DD_APP_KEY antes"; exit 1; }

# Dashboards
for f in infra/datadog/dashboards/*.json; do
  ./docs/observability/templates/api-import.sh dashboard "$f"
done

# Monitors
for f in infra/datadog/monitors/*.json; do
  ./docs/observability/templates/api-import.sh monitor "$f"
done

# SLOs
for f in infra/datadog/slos/*.json; do
  ./docs/observability/templates/api-import.sh slo "$f"
done
```

O script grava IDs em `.dd-state/<kind>/<file>.id` (gitignored) e usa
PUT em runs seguintes — idempotente.

## Etapa 4 — Deploy via Terraform (Opção B — opcional)

Use quando o time já tem state TF para Datadog. Não inicialize TF do
zero se a app não usa TF — não é o problema desta skill resolver.

```bash
cd terraform/datadog
export TF_VAR_dd_api_key="${DD_API_KEY}"     # vem do shell, não tfvars
export TF_VAR_dd_app_key="${DD_APP_KEY}"
terraform init
terraform plan -out=tfplan
# revisar plan
terraform apply tfplan
```

**Nunca** sugira commitar `terraform.tfvars` com as chaves.
Recomende backend remoto (S3 com encryption / TF Cloud) — nunca
state local em prod.

## Etapa 5 — Deploy via GitHub Actions (Opção C)

Gere `.github/workflows/datadog-apply.yml` que:

- Roda em push para `main` que toca `infra/datadog/**`.
- Usa `environment: production` (com required reviewers se quiser
  approval).
- Injeta `DD_API_KEY` e `DD_APP_KEY` de `secrets`.
- Roda o `api-import.sh` em loop nos arquivos.

```yaml
name: Datadog Apply

on:
  push:
    branches: [main]
    paths: ['infra/datadog/**']
  workflow_dispatch:

jobs:
  apply:
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v4
      - name: Apply Datadog artifacts
        env:
          DD_SITE: ${{ vars.DD_SITE }}
          DD_API_KEY: ${{ secrets.DD_API_KEY }}
          DD_APP_KEY: ${{ secrets.DD_APP_KEY }}
        run: |
          chmod +x docs/observability/templates/api-import.sh
          for f in infra/datadog/dashboards/*.json; do
            ./docs/observability/templates/api-import.sh dashboard "$f"
          done
          for f in infra/datadog/monitors/*.json; do
            ./docs/observability/templates/api-import.sh monitor "$f"
          done
```

`vars.DD_SITE` (não-sensível) vai em GitHub Variables; chaves vão em
Secrets. Limite quem pode rodar via `environment`.

## Etapa 6 — Validar pós-deploy

- Listar IDs criados (do output do script ou `terraform output`).
- Links: `https://app.${DD_SITE}/dashboard/<id>`,
  `https://app.${DD_SITE}/monitors/<id>`,
  `https://app.${DD_SITE}/slo?slo_id=<id>`.
- Recomendar smoke test: gerar tráfego no serviço e ver se métricas
  aparecem na janela esperada. Se não aparecem em 5min, debugar:
  - Tag `service:` chegando? (`!service:*` no Metrics Explorer)
  - DD Agent recebendo traces? (logs do sidecar)
  - APM ativado para o `DD_SITE` correto?

## Etapa 7 — Próximos passos

- Documentar IDs criados em `CONTEXT.md` (seção "Recursos Datadog
  ativos") para próxima sessão saber o que já existe.
- Sugerir `terraform plan` ou dry-run em PR como check obrigatório
  (drift detection).
- Confirmar que o monitor está realmente notificando — fazer um
  `@silence` curto para testar o canal sem acordar ninguém.
