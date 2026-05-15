# Datadog SRE — Skill para GitHub Copilot

Skill de observabilidade que padroniza, em **qualquer repositório**, a
forma como times projetam dashboards, monitors e SLOs no Datadog.

Inspirada em Four Golden Signals (Google SRE), RED (Wilkie) e USE
(Gregg). **API-first** (JSON + `curl`), com Terraform como opção.

## O que a skill faz (e o que não faz)

✅ **Faz**, do lado Datadog:
- Dashboards, monitors, SLOs e burn-rate alerts.
- JSON pronto para API + Terraform opcional.
- Análise do repo (Gradle, código, task definition ECS) para entender
  comportamento e usar métricas reais nas queries.

❌ **Não faz**:
- Não modifica instrumentação da aplicação (`build.gradle`, código,
  `application.properties`). Assume que a app já está instrumentada
  via OTel, dd-java-agent ou lib interna.
- Não mexe na task definition ECS — sidecar do DD Agent e FireLens
  já estão configurados pelo time.
- Não gera Terraform/CloudFormation para deploy da app — só para
  recursos Datadog (opcional).

## Segurança de credenciais (regra absoluta)

`DD_API_KEY` e `DD_APP_KEY` **nunca** vão para o git. Em nenhum
arquivo, em nenhuma hipótese. O agente recusa qualquer fluxo que
viole isso.

Credenciais vivem em:

- **Local dev**: `export DD_API_KEY="..."` no shell, ou cofre
  (`1Password CLI`, `aws-vault`, `pass`, macOS Keychain, `direnv` com
  `.envrc` no `.gitignore`).
- **CI**: GitHub Secrets / AWS Secrets Manager → injetadas como env var
  no step.
- **Pipeline AWS**: AWS Secrets Manager → `aws secretsmanager
  get-secret-value` no início do script.

O `api-import.sh` **recusa rodar** se as variáveis não estiverem
exportadas, e **nunca** logga o valor delas.

---

## O que vem incluído

```
.github/
├── copilot-instructions.md            # carregado automático pelo Copilot
├── chatmodes/
│   └── datadog-sre.chatmode.md        # AGENTE principal (selecione no chat)
└── prompts/                            # comandos /reutilizáveis
    ├── dd-bootstrap.prompt.md         # popula a memória do projeto
    ├── dd-dashboard.prompt.md         # cria dashboard
    ├── dd-monitor.prompt.md           # cria monitor(s)
    ├── dd-slo.prompt.md               # cria SLO + burn-rate alerts
    └── dd-deploy.prompt.md            # aplica via curl / TF / CI

docs/observability/
├── README.md                           # este arquivo
├── memory/
│   ├── CONTEXT.md                      # MEMÓRIA viva (o agente lê/atualiza)
│   └── CONTEXT.template.md             # esqueleto da memória
├── references/                         # catálogo curado + URLs canônicas
│   ├── knowledge-base-index.md         # ← índice mestre + Consult Source Policy
│   ├── datadog-formulas-and-functions.md # query language: anomalies/forecast/outliers/etc.
│   ├── instrumentation-profiles.md     # Perfil A/B/C — define o que existe
│   ├── golden-signals.md
│   ├── metrics-ecs-fargate.md          # caminho DD Agent sidecar
│   ├── metrics-aws-fargate.md          # caminho CloudWatch integration
│   ├── metrics-apm.md
│   ├── metrics-java-jvm.md             # JVM + dd-java-agent vs OTel
│   ├── metrics-aws.md                  # Lambda, RDS, SQS, ALB, etc.
│   └── naming-tagging.md
└── templates/
    ├── dashboard.template.json         # esqueleto de dashboard
    ├── monitor.template.json           # esqueleto de monitor
    ├── terraform-module.tf             # módulo TF pronto
    └── api-import.sh                   # import idempotente via API
```

---

## Como usar (passo a passo)

### 1. Abrir o repositório no VS Code com GitHub Copilot Chat ativado

A skill é detectada automaticamente. Você verá:

- O `copilot-instructions.md` é lido em toda conversa do Copilot Chat.
- Em **Copilot Chat → seletor de modo**, aparece o chat mode
  **"Datadog SRE"**.
- No prompt do Copilot Chat, digitando `/` aparecem os comandos
  `dd-bootstrap`, `dd-dashboard`, `dd-monitor`, `dd-slo`, `dd-deploy`.

> **Pré-requisito**: VS Code com extensão GitHub Copilot Chat
> (versão que suporta custom chat modes — disponível em VS Code stable
> a partir das releases recentes; em algumas builds está sob "preview").

### 2. Primeira interação — popular a memória

```
@workspace use o modo Datadog SRE
/dd-bootstrap
```

O agente:

1. Varre o repo (linguagens, IaC, dependências, integrações).
2. Pergunta **só o que não conseguiu inferir** (site Datadog, SLOs,
   canais de alerta, etc).
3. Preenche `docs/observability/memory/CONTEXT.md`.
4. Mostra o diff antes de gravar.

> A memória **é versionada no git**. Faz parte do projeto.
> Múltiplos devs compartilham o mesmo contexto.

### 3. Gerar um dashboard

```
/dd-dashboard
```

O agente:

1. Confirma `service`, `env`, tipo de workload.
2. Pergunta **escopo** (overview / endpoint deep-dive / infra / deps).
3. Pergunta **formato** (JSON, Terraform ou ambos).
4. Mostra o **plano** (grupos de widgets) antes de gerar.
5. Gera o artefato preenchendo `dashboard.template.json`.
6. Sugere próximos passos.

### 4. Gerar monitors

```
/dd-monitor
```

Tipicamente entrega um **pacote de 4 Golden Signals** (Latency, Traffic,
Errors, Saturation) por serviço, ou um sinal isolado. Todos com:

- Multi-alert por tag relevante.
- Threshold derivado de SLO (ou marcado `# TODO: validar`).
- Mensagem estruturada (Sintoma / Impacto / Triage / Runbook).
- Canal correto por severidade.

### 5. Criar SLO

```
/dd-slo
```

Gera SLO `metric` time-slice + **2 burn-rate alerts** (fast burn 1h /
slow burn 6h) — recomendação Google SRE workbook.

### 6. Aplicar no Datadog

```
/dd-deploy
```

Três caminhos:

#### (a) Via `curl` (rápido)

```bash
export DD_SITE="datadoghq.com"        # ou seu site
export DD_API_KEY="..."
export DD_APP_KEY="..."

./docs/observability/templates/api-import.sh dashboard ./infra/datadog/dashboards/api.json
./docs/observability/templates/api-import.sh monitor   ./infra/datadog/monitors/error-rate.json
./docs/observability/templates/api-import.sh slo       ./infra/datadog/slos/availability.json
```

O script é **idempotente**: grava o ID em `.dd-state/` e usa PUT em
runs seguintes. Adicione `.dd-state/` ao `.gitignore` ou versione se
preferir.

#### (b) Via Terraform

```bash
cd terraform/datadog
terraform init
terraform plan -var "service=api" -var "env=prod" -var "team=platform"
terraform apply
```

Use `docs/observability/templates/terraform-module.tf` como base.

#### (c) Via CI

O agente gera um workflow `.github/workflows/datadog-apply.yml` com
plan em PR, apply em main, environment com approval.

---

## Como obter e expor `DD_API_KEY` e `DD_APP_KEY`

### Criar as chaves no Datadog

- **API key**: Datadog → Organization Settings → API Keys → New key.
- **Application key**: Organization Settings → Application Keys → New
  key. Use uma key **dedicada** para automação (scope mínimo:
  `dashboards_read/write`, `monitors_read/write`, `slos_read/write`).

### Como expor no shell (NUNCA commitar)

```bash
# Opção 1: shell local (sessão atual)
export DD_SITE="datadoghq.com"
export DD_API_KEY="..."   # cole aqui só durante a sessão
export DD_APP_KEY="..."

# Opção 2: secret manager / cofre (preferida)
export DD_API_KEY="$(op read 'op://Engineering/Datadog/api-key')"            # 1Password CLI
export DD_API_KEY="$(aws secretsmanager get-secret-value \
  --secret-id datadog/api-key --query SecretString --output text)"           # AWS Secrets Manager
export DD_API_KEY="$(security find-generic-password -s 'dd-api-key' -w)"     # macOS Keychain
export DD_API_KEY="$(pass show datadog/api-key)"                             # pass (Linux)

# Opção 3: direnv com .envrc (lembre de adicionar `.envrc` ao .gitignore!)
cat > .envrc <<'EOF'
export DD_API_KEY="$(op read 'op://Engineering/Datadog/api-key')"
export DD_APP_KEY="$(op read 'op://Engineering/Datadog/app-key')"
EOF
direnv allow
```

### Em CI (GitHub Actions)

```yaml
env:
  DD_SITE: ${{ vars.DD_SITE }}            # variable, não-sensível
  DD_API_KEY: ${{ secrets.DD_API_KEY }}   # secret, mascarado em logs
  DD_APP_KEY: ${{ secrets.DD_APP_KEY }}
```

### Em Terraform

`TF_VAR_dd_api_key` via env var ou TF Cloud workspace variables.
**Nunca** em `terraform.tfvars` versionado.

### Se você suspeita que chave vazou

1. Rotacione **imediatamente** em Organization Settings → API Keys
   (delete a antiga).
2. Remova do histórico git (`git filter-repo`, `bfg-repo-cleaner`).
3. Reforce o `.gitignore` para o padrão.
4. Audite chamadas suspeitas em Datadog → Usage → API.

---

## Por que o agente sempre pergunta antes

Princípio: **observabilidade é decisão de produto**, não preferência
estética. O agente:

- Pergunta o **formato** (JSON / TF) porque define o ciclo de vida:
  JSON é bom para prototipar; TF é bom quando o time já versiona infra.
- Pergunta o **escopo** porque um dashboard "tudo" é pior que um
  dashboard focado.
- Pergunta o **threshold** quando não há SLO porque chutar limite é
  fonte número 1 de ruído.

---

## Princípios SRE codificados aqui

| Princípio | Como aparece na skill |
|-----------|------------------------|
| Four Golden Signals | Cada widget/monitor é rotulado com o sinal coberto |
| RED para serviços | Templates de dependência externa e endpoint |
| USE para recursos | Templates de Fargate/RDS/SQS |
| SLO-driven alerting | Burn-rate alerts (fast/slow), threshold derivado de error budget |
| Multi-alert | `by {tag}` obrigatório em monitors dimensionais |
| Unified Service Tagging | `env`/`service`/`version` em toda query |
| Runbook attached | Mensagem de monitor tem seção Runbook |
| No-data handling | `notify_no_data` + `no_data_timeframe` por default |
| Deploy correlation | Event timeline de deploys em dashboards |

---

## Estendendo a skill

- **Nova métrica/integração**: adicione em
  `docs/observability/references/` e referencie no chatmode.
- **Novo prompt**: crie `.github/prompts/dd-<nome>.prompt.md`.
- **Novo template**: coloque em `docs/observability/templates/` e
  cite no chatmode (seção "Templates que você usa").
- **Personalizar o agente**: edite
  `.github/chatmodes/datadog-sre.chatmode.md`. Mude tom, princípios,
  defaults.

---

## Referências externas

- Google SRE Book: https://sre.google/sre-book/monitoring-distributed-systems/
- RED Method: https://www.weave.works/blog/the-red-method-key-metrics-for-microservices-architecture/
- USE Method: https://www.brendangregg.com/usemethod.html
- Datadog Dashboards API: https://docs.datadoghq.com/api/latest/dashboards/
- Datadog Monitors API: https://docs.datadoghq.com/api/latest/monitors/
- Datadog SLOs API: https://docs.datadoghq.com/api/latest/service-level-objectives/
- Datadog Terraform Provider: https://registry.terraform.io/providers/DataDog/datadog/latest/docs
- GitHub Copilot custom chat modes: https://code.visualstudio.com/docs/copilot/copilot-customization
- GitHub Copilot prompt files: https://code.visualstudio.com/docs/copilot/copilot-customization#_reusable-prompt-files-experimental
