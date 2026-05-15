# Métricas Datadog — APM (Traces & Spans)

Referência oficial:
- https://docs.datadoghq.com/tracing/metrics/metrics_namespace/
- https://docs.datadoghq.com/tracing/metrics/

## Modelo mental

Datadog APM expõe métricas em **três camadas**:

1. **Service-level**: `trace.<framework>.request.*` — uma série por
   serviço.
2. **Resource-level** (`by {resource_name}`): mesma métrica
   dimensionalizada por endpoint/operação.
3. **Span-level**: para spans não-request (DB queries, cache, fila),
   métricas no formato `trace.<operation>.*`.

Onde `<framework>` é o nome do integrations APM detectado, ex:
`express`, `fastify`, `flask`, `django`, `gin`, `spring`, `dotnet`.

---

## Métricas principais

### Requests (por serviço)

| Métrica | Tipo | O que é |
|---------|------|---------|
| `trace.<framework>.request.hits`            | count | total de requests |
| `trace.<framework>.request.hits.by_http_status` | count | hits por `http.status_code` |
| `trace.<framework>.request.errors`          | count | requests com erro (status 5xx ou exceção) |
| `trace.<framework>.request.duration`        | gauge/distribution | latência (use `.percentile` ou `p50/p95/p99`) |
| `trace.<framework>.request.apdex`           | gauge | apdex score |

### Spans não-request (DB, cache, HTTP client externo, fila)

| Métrica | Exemplos de `<operation>` |
|---------|---------------------------|
| `trace.<operation>.hits`     | `postgres.query`, `redis.command`, `http.request` (client) |
| `trace.<operation>.errors`   | idem |
| `trace.<operation>.duration` | idem |

Estas métricas vêm **automaticamente** quando você usa o tracer
oficial — não precisa instrumentar manualmente as bibliotecas suportadas.

### Tags importantes em spans

- `service`, `env`, `version`, `resource_name`
- `http.method`, `http.status_code`, `http.url`
- `db.type`, `db.statement` (cuidado com PII), `db.instance`
- `peer.service`, `peer.hostname` — para dependências externas
- `error`, `error.type`, `error.msg`

---

## Como montar Golden Signals com APM

### Latência (p99 por endpoint)

```
p99:trace.express.request.duration{$env,service:$service} by {resource_name}
```

Para **separar latência de sucesso** (recomendado):

```
p99:trace.express.request.duration{$env,service:$service,!http.status_code:5*} by {resource_name}
```

### Tráfego (RPS)

```
sum:trace.express.request.hits{$env,service:$service}.as_rate()
```

`.as_rate()` converte o count em "por segundo" respeitando a janela do
gráfico.

### Error rate (%)

```
(
  sum:trace.express.request.errors{$env,service:$service}.as_count()
  /
  sum:trace.express.request.hits{$env,service:$service}.as_count()
) * 100
```

**Use sempre** `.as_count()` no numerador **e** denominador. Misturar
unidades dá resultado errado.

### Apdex

```
avg:trace.express.request.apdex{$env,service:$service}
```

Apdex T padrão Datadog = 500ms (configurável por serviço na UI).

---

## Padrões RED prontos por dependência externa

### Chamada HTTP outbound (axios, requests, etc)

```
# Rate
sum:trace.http.request.hits{$env,service:$service,peer.service:meta-api}.as_rate()

# Errors
sum:trace.http.request.errors{$env,service:$service,peer.service:meta-api}.as_count()

# Duration p95
p95:trace.http.request.duration{$env,service:$service,peer.service:meta-api}
```

### Query no DB

```
p95:trace.postgres.query.duration{$env,service:$service} by {resource_name}
```

`resource_name` no postgres = o texto da query (normalizado pelo tracer).

### Operação Redis

```
sum:trace.redis.command.errors{$env,service:$service} by {resource_name}
```

---

## Trace Analytics & Distribution Metrics

Para queries que precisam de **alta cardinalidade** (por
`customer_id`, `tenant`, etc), use **trace analytics** em vez das
métricas pré-agregadas:

- Trace search: `service:api env:prod @customer_id:42 status:error`
- Distribution metrics (`dogstatsd` com tipo `d`) permitem percentis
  reais agregáveis cross-tag.

---

## Defaults recomendados para monitors APM

| Monitor | Default | Janela | Notas |
|---------|---------|--------|-------|
| `p99 duration` > X | derivar do SLO. Default 1s para APIs internas, 500ms para APIs públicas | 5-10m | Multi-alert por `resource_name` se relevante |
| `error rate %` > X | derivar do SLO. Default 1% crit / 0.5% warn | 10m | `.as_count()` em ambos os lados |
| `throughput` queda anômala | `anomalies(...)` com agile, 3 std | 15m | Útil para detectar dead service |
| `apdex` < 0.9 | derivar do alvo de UX | 10m | Lembrar de configurar T por serviço |

---

## Cuidados

- **Cardinalidade de `resource_name`**: rotas com IDs no path (`/users/42`)
  geram alta cardinalidade. Configure o tracer para **normalizar**
  (`/users/:id`) — todos os tracers oficiais Datadog fazem isso para
  frameworks suportados, mas em código custom você precisa setar
  manualmente.
- **Métricas APM têm 15 min de retenção** na granularidade mais alta.
  Para histórico longo, use **distribution metrics** customizadas.
- **`request.duration`** já é uma distribution — você pode pedir
  qualquer percentil. Para count, use `request.hits`.
