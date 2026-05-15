---
mode: 'agent'
description: 'Cria SLOs Datadog (event-based ou metric-based) com error budget, burn rate alerts e monitors associados.'
tools: ['codebase', 'search', 'editFiles', 'fetch']
---

# /dd-slo — Criar SLO no Datadog

## Etapa 1 — Memória + alvo

Ler `CONTEXT.md`. Confirmar `service` e `env`.

## Etapa 2 — Perguntar

1. **Tipo de SLI** (Service Level Indicator):
   - **Availability**: % de requests com status < 500
   - **Latency**: % de requests abaixo de X ms
   - **Throughput**: requests bem-sucedidos / requests esperados
   - **Freshness/Lag**: % do tempo em que consumer lag < X
   - **Quality custom**: definir com o usuário
2. **Target SLO**: 99%, 99.5%, 99.9%, 99.95%? (lembrar trade-off de
   custo vs confiabilidade)
3. **Janela**: 7d, 30d, 90d (rolling)? `time_slice` ou `monitor`-based?
4. **Burn rate alerts**: Datadog/SRE recomenda 2 janelas
   (fast/slow burn). Explicar e sugerir:
   - Fast burn: queimar 2% do budget em 1h → page (P1)
   - Slow burn: queimar 10% do budget em 6h → ticket (P2)
5. **Formato**: JSON / Terraform / ambos?

## Etapa 3 — Tipo de SLO no Datadog

Você decide entre:

- **`metric` SLO** (time slice): usa duas séries numerator/denominator
  ou `time_slice` (Datadog new). Bom para "% de 5min windows healthy".
- **`monitor` SLO**: SLI vem do estado de um monitor (uptime). Bom para
  composites de availability.

## Etapa 4 — Gerar

JSON SLO time-slice (availability):

```json
{
  "name": "[prod][api] Availability 99.9% (30d)",
  "description": "SLO de disponibilidade da API pública. SLI: requests com status_code:[200..499]. Budget: 0.1% = 43.2 min/30d.",
  "type": "time_slice",
  "sli_specification": {
    "time_slice": {
      "query": {
        "formulas": [{"formula": "query1"}],
        "queries": [{
          "name": "query1",
          "data_source": "metrics",
          "query": "sum:trace.servlet.request.hits{env:prod,service:api,!http.status_code:5*}.as_count() / sum:trace.servlet.request.hits{env:prod,service:api}.as_count()"
        }]
      },
      "comparator": ">=",
      "threshold": 0.999,
      "query_interval_seconds": 60
    }
  },
  "thresholds": [
    {"timeframe": "30d", "target": 99.9, "warning": 99.95}
  ],
  "tags": ["env:prod", "service:api", "team:platform", "signal:golden-errors"]
}
```

Burn rate monitors (2 obrigatórios):

```json
{
  "name": "[P1][prod][api] SLO fast burn (2% budget in 1h)",
  "type": "slo alert",
  "query": "burn_rate(\"<slo_id>\").over(\"1h\").long_window(\"5m\") > 14.4",
  "message": "...runbook..."
}
```

(14.4 = burn rate que consome 2% do budget de 30d em 1h)

E o slow burn (`6h` long, `30m` short, threshold ~6).

## Etapa 5 — Terraform (se pedido)

```hcl
resource "datadog_service_level_objective" "api_availability" {
  name        = "[prod][api] Availability 99.9% (30d)"
  type        = "metric"
  description = "..."

  query {
    numerator   = "sum:trace.servlet.request.hits{env:prod,service:api,!http.status_code:5*}.as_count()"
    denominator = "sum:trace.servlet.request.hits{env:prod,service:api}.as_count()"
  }

  thresholds {
    timeframe = "30d"
    target    = 99.9
    warning   = 99.95
  }

  tags = ["env:prod", "service:api", "team:platform"]
}

resource "datadog_monitor" "slo_fast_burn" {
  name    = "[P1][prod][api] SLO fast burn (2% in 1h)"
  type    = "slo alert"
  message = "..."
  query   = "burn_rate(\"${datadog_service_level_objective.api_availability.id}\").over(\"1h\").long_window(\"5m\") > 14.4"
  tags    = ["env:prod", "service:api", "severity:p1"]
}
```

## Etapa 6 — Saída

- SLO + 2 burn-rate monitors
- Cálculo do error budget em **minutos** (faz sentido humano)
- Próximos passos: incluir widget de SLO compliance no dashboard,
  documentar política de error budget (o que acontece quando queima),
  patch ao `CONTEXT.md`
