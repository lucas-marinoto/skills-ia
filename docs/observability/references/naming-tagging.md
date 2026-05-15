# Convenções de Naming & Tagging

Toda a observabilidade gerada por esta skill segue **as mesmas convenções**.

## Tags obrigatórias (Unified Service Tagging)

Datadog "Unified Service Tagging" — três tags formam o tripé:

- `env:<prod|stg|dev|...>`
- `service:<service-name>`
- `version:<semver-or-git-sha>`

Referência: https://docs.datadoghq.com/getting_started/tagging/unified_service_tagging/

Configurar:

- **Container**: env vars `DD_ENV`, `DD_SERVICE`, `DD_VERSION` (ou
  labels `com.datadoghq.tags.env|service|version`).
- **Lambda**: tags da função `env:`, `service:`, `version:`.
- **Agent**: `tags:` no `datadog.yaml` (cobre métricas de infra).

## Tags recomendadas adicionais

| Tag           | Para que serve |
|---------------|----------------|
| `team:<x>`    | Roteamento de alerta e dashboards por time |
| `region:<x>`  | Multi-region |
| `cost-center:<x>` | FinOps / chargeback |
| `tier:<edge\|core\|data>` | Diferenciar serviços críticos |
| `runtime:<node20\|python311\|...>` | Detectar regressão por versão de runtime |

## Nome de monitor

Padrão: `[<sev>][<env>][<service>] <descrição curta> (<framework>: <signal>)`

Exemplos:

- `[P1][prod][api] Error rate > 1% (Golden: Errors)`
- `[P2][prod][worker] SQS backlog > 1000 (USE: Saturation)`
- `[P3][stg][api] p99 latency > 1s (Golden: Latency)`

Por quê esse padrão:

- `[<sev>]` permite filtrar por severidade na UI.
- `[<env>]` permite silenciar dev/stg em massa.
- `[<service>]` permite agrupamento.
- `(<framework>: <signal>)` permite enxergar cobertura SRE em listing.

## Nome de dashboard

Padrão: `<Service> — <Escopo> (<Audiência>)`

Exemplos:

- `api — Service Overview (SRE)`
- `worker — Queue Health (Engineering)`
- `api — Cost & Capacity (FinOps)`

## Nome de SLO

Padrão: `[<env>][<service>] <SLI desc> <target>% (<window>)`

Exemplos:

- `[prod][api] Availability 99.9% (30d)`
- `[prod][api] p99 latency < 1s 99% (7d)`

## Variáveis de template de dashboard

Sempre inclua:

- `$env` (default = `prod`)
- `$service` (default = serviço principal)
- `$version` (default = `*`)

E quando aplicável: `$region`, `$customer`, `$tenant`.

## Anti-padrões

- Tag `environment:` em vez de `env:` — Datadog **espera** `env:`
  para várias features (APM, SLO, Watchdog).
- `service:` com mistura de hifens e underscores (`my-svc` vs
  `my_svc`) — escolha uma convenção.
- `version:latest` — quebra detecção de regressão por versão.
- Tag de alta cardinalidade (`user_id`, `request_id`) em **métricas**.
  Use em **logs/traces**, não em métricas — explode custo e
  cardinality.
