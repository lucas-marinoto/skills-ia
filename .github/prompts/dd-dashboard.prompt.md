---
mode: 'agent'
description: 'Gera um dashboard Datadog seguindo Golden Signals / RED / USE. Entrega em JSON, Terraform ou ambos.'
tools: ['codebase', 'search', 'editFiles', 'fetch']
---

# /dd-dashboard — Criar dashboard Datadog

Você vai gerar um dashboard **completo e acionável**.

## Etapa 1 — Carregar memória, confirmar alvo e perfil

1. Leia `docs/observability/memory/CONTEXT.md`. Sem memória →
   oriente rodar `/dd-bootstrap`.
2. **Verificar perfil de instrumentação** (`CONTEXT.md → §3`):
   - Sem perfil registrado → pergunte ou faça diagnóstico antes de
     continuar (ver `references/instrumentation-profiles.md`).
   - **O perfil determina os grupos de widgets do dashboard**:
     - Perfil A → inclui grupo JVM, queries `trace.servlet.*`.
     - Perfil B → sem JVM, usa logs/Trace Analytics, inclui nota
       de "o que está faltando e por quê".
     - Perfil C → usa `trace.web.request.*`, sem JVM.
3. Confirme em uma frase: `service`, `env`, tipo de workload.

## Etapa 2 — Perguntar formato e escopo

Use `AskUserQuestion` (ou pergunta direta):

1. **Escopo do dashboard**:
   - (a) **Service overview** — Golden Signals do serviço + USE da
     infra + RED de dependências (default)
   - (b) **Deep dive endpoint/rota** — RED por resource_name + traces
   - (c) **Infraestrutura** — só USE da compute (Fargate/ECS task)
   - (d) **Dependências externas** — só RED das APIs/DB/fila
2. **Formato de entrega**: JSON Datadog, Terraform
   (`datadog_dashboard_json`) ou ambos?
3. **Template variables**: confirmar `env`, `service`, `version` (default)
   e perguntar se quer outras (ex: `region`, `customer`).

## Etapa 3 — Projetar (mostrar antes de gerar)

Apresente em 3-6 bullets os **grupos de widgets** que vão entrar.
Exemplo para Service Overview de uma API HTTP em Fargate:

> Vou gerar 5 grupos:
> 1. **[Golden] Header**: SLO compliance, error budget restante, deploys
>    recentes (event overlay)
> 2. **[Golden: Traffic + Latency]**: throughput (req/s), p50/p95/p99,
>    apdex
> 3. **[Golden: Errors]**: error rate %, top resource_names com erro,
>    breakdown por status_code
> 4. **[USE] Fargate**: CPU%, mem%, task count desired vs running,
>    network in/out
> 5. **[RED] Dependências**: latência e error rate por dependência
>    (Meta API, RDS, SQS, Redis)

Aguarde "ok" ou ajuste antes de prosseguir.

## Etapa 4 — Gerar

Use `docs/observability/templates/dashboard.template.json` como base.
Para cada widget:

- Title prefixa com tag de framework: `[Golden: Latency]`, `[RED: Errors]`,
  `[USE: Saturation]`
- Queries usam `$env`, `$service`, `$version` (template variables)
- Métricas vêm do catálogo em `docs/observability/references/`
- Inclua **comparação** com período anterior em widgets-chave
  (`compare_to: week_before`)
- **Deploy markers**: widget de event timeline com
  `tags:deployment,service:$service`

Para cada decisão não-óbvia, comente no JSON ou abaixo dele.

## Etapa 5 — Terraform (se solicitado)

Gere bloco com `datadog_dashboard_json`:

```hcl
resource "datadog_dashboard_json" "service_overview" {
  dashboard = file("${path.module}/dashboards/<service>-overview.json")
}
```

Ou versão HCL nativa com `datadog_dashboard` se o time preferiu manter no
Terraform direto (consultar `CONTEXT.md` → "Decisão de provisionamento").

## Etapa 6 — Saída

Entregue:

- O JSON / TF
- Comando `curl` pronto (do `api-import.sh`) para deploy se for API
- 2-4 "próximos passos sugeridos" (criar monitors associados, SLO,
  runbook, etc)
- Patch sugerido para `CONTEXT.md` se aprendeu algo novo
