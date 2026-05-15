---
mode: 'agent'
description: 'Gera monitors Datadog mapeados a Golden Signals / RED / USE, com thresholds justificados, notificações e runbook.'
tools: ['codebase', 'search', 'editFiles', 'fetch']
---

# /dd-monitor — Criar monitor(s) Datadog

## Etapa 1 — Memória + perfil + notificações

1. Ler `docs/observability/memory/CONTEXT.md`. Sem memória → mandar
   rodar `/dd-bootstrap`.
2. Confirmar em uma frase: `service`, `env`, tipo de workload.
3. **Verificar perfil de instrumentação** (`CONTEXT.md → §3`):
   - Perfil A, B ou C? Sem perfil registrado → **pergunte antes de
     continuar** (ver `references/instrumentation-profiles.md`).
   - O perfil define quais métricas existem e portanto quais queries
     são válidas. Nunca gere `trace.servlet.*` para Perfil B.
4. **Verificar canais de notificação** (`CONTEXT.md → §11`):
   - Se existem → confirme: "Usarei `@pagerduty-prod` para P1 e
     `@slack-eng-alerts` para P2 — correto?"
   - Se vazios → **pergunte antes de gerar**:
     > "Como o time quer ser alertado? Preciso do canal por
     > severidade:
     > - P1 (paging): PagerDuty, Opsgenie, SMS?
     > - P2 (alerta horário comercial): Slack, Teams, email?
     > - P3 (informativo): email, Slack baixo volume?
     > - Tem ServiceNow ou ticketing integrado?"

## Etapa 2 — Perguntar

1. **Que sinal o monitor cobre?**
   - (a) Pacote Golden Signals adaptado ao perfil de instrumentação
   - (b) Sinal específico
   - (c) Recurso (USE: CPU/mem/queue/heap JVM — só Perfil A tem JVM)
   - (d) Dependência externa (RED)
2. **Thresholds**: o usuário tem SLO/baseline?
   - Sim → derivar threshold.
   - Não → propor default da indústria e marcar `# TODO: validar`.
3. **Formato**: JSON (default), Terraform ou ambos?

## Etapa 3 — Projetar por perfil (mostrar antes de gerar)

Liste em bullets os monitors, cada um com:

- Sinal coberto (Golden/RED/USE) e perfil de instrumentação requerido
- Query Datadog — **valide contra o perfil ativo**
- Threshold + janela
- Canal de notificação (confirmado na Etapa 1)
- Multi-alert? Por qual tag?

### Exemplo — Perfil A (DD Java Agent, Spring Boot em Fargate)

> **1. [Golden: Latency] p99 request duration**
>    - Query: `avg(last_5m):p99:trace.servlet.request.duration{env:prod,service:api} by {resource_name}`
>    - Critical: > 1s | Warning: > 700ms | Multi-alert por `resource_name`
>    - Notifica: `@<CANAL_P2>` (confirmar com usuário)
>
> **2. [Golden: Traffic] Anomaly em throughput**
>    - Query: `anomalies(sum:trace.servlet.request.hits{env:prod,service:api}.as_rate(), 'agile', 3, direction='both')`
>    - Notifica: `@<CANAL_P2>`
>
> **3. [Golden: Errors] error rate > 1%**
>    - Query: `sum(last_10m):(sum:trace.servlet.request.errors{env:prod,service:api}.as_count() / sum:trace.servlet.request.hits{env:prod,service:api}.as_count()) * 100 > 1`
>    - Notifica: `@<CANAL_P1>` (P1, paging)
>
> **4. [USE: Utilization] JVM heap > 85%** ← só Perfil A
>    - Query: `avg(last_10m):avg:jvm.heap_memory{env:prod,service:api} / avg:jvm.heap_memory_max{env:prod,service:api} * 100 > 85`
>    - Notifica: `@<CANAL_P2>`
>
> **5. [USE: Utilization] Fargate CPU > 80%**
>    - Query: `avg(last_10m):avg:container.cpu.usage{env:prod,service:api} / avg:container.cpu.limit{env:prod,service:api} * 100 > 80`
>    - Notifica: `@<CANAL_P2>`

### Exemplo — Perfil B (OTel-only, sem DD Java Agent)

> **AVISO**: `trace.servlet.*` e `jvm.*` **não existem** neste perfil.
> Usar fontes alternativas: logs (FireLens), container metrics e
> Trace Analytics.
>
> **1. [Golden: Errors] monitor baseado em logs**
>    - Type: `log alert`
>    - Query: `service:<service> AND status:error`
>    - Rollup: count por 10m
>    - Critical: > N erros (baseline a definir)
>    - Notifica: `@<CANAL_P1>`
>
> **2. [Golden: Latency] p99 via Trace Analytics**
>    - Type: `trace-analytics alert`
>    - Se houver OTel Metrics SDK: `p99:http.server.request.duration{...}`
>    - Senão: monitor de trace com `@duration:>1000000000` (nanosegundos)
>    - Notifica: `@<CANAL_P2>`
>
> **3. [USE: Utilization] Fargate CPU** ← sempre disponível
>    - Query: igual ao Perfil A (container metrics são independentes)
>    - Notifica: `@<CANAL_P2>`
>
> **4. [Recomendação ao usuário]**
>    - JVM sem dados → sugerir: (a) Micrometer + dogstatsd para heap,
>      ou (b) migrar para Perfil A/C para tudo automático.
>    - Notifica `@slack-eng-alerts` (P2)
>
> **5. [USE: Saturation] CPU Fargate task > 80%**
>    - Query: `avg(last_10m):avg:aws.ecs.cpuutilization{servicename:api,env:prod} by {servicename}`
>    - Critical: > 80% por 10min (cabeçalho antes do autoscale falhar)

Aguarde aprovação.

## Etapa 4 — Gerar

Use `docs/observability/templates/monitor.template.json`. Para **cada**
monitor garanta:

### Campos obrigatórios

- `name`: padrão `[severity][env][service] <descrição curta> (Golden:
  X)` — ex: `[P1][prod][api] Error rate > 1% (Golden: Errors)`
- `type`: `query alert`, `metric alert`, `service check`, `composite`,
  `slo alert`, conforme caso
- `query`: respeitando tags da memória
- `message`: estrutura mínima:

```markdown
## Sintoma
<o que está acontecendo>

## Impacto
<o que o usuário final percebe>

## Triage
1. Olhe o dashboard: <link>
2. Correlacione com deploys recentes: <link>
3. Verifique dependências: <link>

## Runbook
<link interno>

## Donos
@team-x

{{#is_alert}}🚨 ALERTA{{/is_alert}}
{{#is_recovery}}✅ RECUPERADO{{/is_recovery}}

@slack-channel @pagerduty-...
```

- `tags`: pelo menos `env`, `service`, `team`, `severity`, `signal`
  (golden/red/use)
- `options`:
  - `notify_audit: true` para prod
  - `notify_no_data: true` em métricas de disponibilidade, com
    `no_data_timeframe` ajustado
  - `renotify_interval`: 60 para P1, 240+ para P2
  - `evaluation_delay`: 60-300 se métrica via CloudWatch (latência da
    integração AWS)
  - `new_host_delay`: 300 em ambientes com autoscale

### Multi-alert

Use `by {tag}` quando faz sentido dimensionalizar. Evite alerta agregado
"prod+staging".

### Composite quando reduz ruído

Se o monitor isolado é ruidoso (ex: spike de latência sozinho), considere
**composite** combinando 2 sinais (ex: `latência alta AND throughput
significativo`).

## Etapa 5 — Terraform (se solicitado)

```hcl
resource "datadog_monitor" "error_rate" {
  name    = "[P1][prod][${var.service}] Error rate > 1% (Golden: Errors)"
  type    = "query alert"
  message = templatefile("${path.module}/messages/error_rate.tftpl", {...})
  query   = <<-EOT
    sum(last_10m):(
      sum:trace.servlet.request.errors{env:prod,service:${var.service}}.as_count()
      /
      sum:trace.servlet.request.hits{env:prod,service:${var.service}}.as_count()
    ) * 100 > 1
  EOT

  monitor_thresholds {
    critical = 1
    warning  = 0.5
  }

  notify_no_data      = true
  no_data_timeframe   = 20
  renotify_interval   = 60
  evaluation_delay    = 60
  require_full_window = false
  notify_audit        = true

  tags = ["env:prod", "service:${var.service}", "team:${var.team}",
          "severity:p1", "signal:golden-errors"]
}
```

## Etapa 6 — Saída

- JSON/TF dos monitors
- Comando `curl` pronto (loop sobre os monitors)
- Próximos passos: criar SLO sobre o mesmo SLI, anexar runbook real,
  adicionar ao dashboard como widget
- Patch sugerido para `CONTEXT.md` se descobriu novo SLO/canal
