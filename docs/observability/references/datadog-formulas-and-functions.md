# Datadog Query Language — Fórmulas e Funções

> **Fonte canônica**: https://docs.datadoghq.com/dashboards/functions/
> Esta referência **resume** a doc oficial. Para casos não-óbvios,
> sempre `fetch` da fonte e cite.

---

## Anatomia de uma query Datadog

```
<aggregation>:<metric>{<tag-filter>} by {<group-by>}.<function>().<rollup>
```

Exemplo concreto:

```
sum:trace.servlet.request.errors{env:prod,service:api} by {resource_name}.as_count().rollup(sum, 60)
```

- **aggregation** (`sum`, `avg`, `min`, `max`, `percentile`, `p99`, ...) → como agregar pontos vindos de hosts/tasks diferentes
- **metric** → nome da métrica
- **tag-filter** (`{env:prod,!status:error}`) → escopo
- **group by** (`by {resource_name}`) → dimensionaliza o resultado (multi-alert, multi-série)
- **function** → transformação no resultado (ver abaixo)
- **rollup** → granularidade temporal explícita

---

## 1. Funções de count / rate

### `.as_count()`

Converte uma métrica do tipo `RATE` ou `COUNT` para **count absoluto**
no rollup atual.

**Use quando**: precisa fazer **divisão de counters** (ex: error rate %).

```
( sum:trace.servlet.request.errors{...}.as_count()
  /
  sum:trace.servlet.request.hits{...}.as_count() ) * 100
```

⚠️ **Sem `.as_count()` em ambos os lados**, a divisão dá número errado.
Sempre os dois lados, sempre.

### `.as_rate()`

Converte para **por-segundo** (RPS).

**Use quando**: throughput em gráficos.

```
sum:trace.servlet.request.hits{$env,$service}.as_rate()
```

---

## 2. `anomalies()` — detecção de anomalia

**Fonte**: https://docs.datadoghq.com/monitors/types/anomaly/

```
anomalies(<query>, '<algorithm>', <bounds>, direction='<direction>')
```

| Parâmetro | Opções | Quando usar |
|-----------|--------|-------------|
| algorithm | `basic` | métricas com pouco histórico (< 2h), reage rápido |
|           | `agile` | métricas com sazonalidade diária/horária, ajusta a tendência |
|           | `robust` | métricas estáveis, ignora picos transientes |
| bounds    | `2` a `5` (desvios padrão) | `3` é o default razoável |
| direction | `above` / `below` / `both` | queda de tráfego = `below` ou `both` |

**Exemplo — queda anômala em throughput**:

```
anomalies(sum:trace.servlet.request.hits{$env,$service}.as_rate(), 'agile', 3, direction='both')
```

⚠️ **Não use** `anomalies()` em métrica com volume muito baixo —
falsos positivos. Mínimo recomendado: ~1 ponto a cada 30s, com >24h de
histórico.

---

## 3. `forecast()` — previsão (capacity planning)

**Fonte**: https://docs.datadoghq.com/monitors/types/forecasts/

```
forecast(<query>, '<algorithm>', <deviations>)
```

Algoritmos: `linear` (tendência linear), `seasonal` (sazonalidade).

**Exemplo — disco cheio em N dias**:

```
forecast(avg:system.disk.used{$env,$service}.as_count() / avg:system.disk.total{$env,$service}.as_count() * 100, 'linear', 1)
```

**Use para monitor preditivo** (`forecast alert` type): "vamos estourar
em < 7 dias?".

---

## 4. `outliers()` — detecção de host/task fora do padrão

**Fonte**: https://docs.datadoghq.com/monitors/types/outlier/

```
outliers(<query-grouped>, '<algorithm>', <tolerance>)
```

Algoritmos: `MAD` (Median Absolute Deviation — robusto), `DBSCAN`
(clustering), `scaledMAD`, `scaledDBSCAN`.

**Exemplo — task com CPU fora do padrão das outras**:

```
outliers(avg:container.cpu.usage{$env,$service} by {task_arn}, 'MAD', 3)
```

⚠️ **Precisa de grupo** com >3 séries (`by {task_arn}`) para fazer
sentido.

---

## 5. Funções de transformação temporal

### `.rollup(<func>, <interval-sec>)`

Força granularidade temporal específica.

```
sum:trace.servlet.request.hits{...}.rollup(sum, 60)   # 1 ponto/minuto
```

Funções aceitas: `sum`, `avg`, `min`, `max`, `count`.

⚠️ **Não use `rollup(avg, ...)` em métrica de count** — dilui o sinal.
Use `rollup(sum, ...)` para counts.

### `.fill(<method>, <limit-sec>)`

Como preencher buracos.

```
sum:trace.servlet.request.hits{...}.fill(zero, 60)    # zero para até 60s
sum:trace.servlet.request.hits{...}.fill(last, 120)   # último valor por 120s
sum:trace.servlet.request.hits{...}.fill(linear, 300) # interpolação linear
sum:trace.servlet.request.hits{...}.fill(null)        # não preencher
```

⚠️ **Default é `linear` para gauge, `zero` para count** — verifique a
expectativa antes de mudar.

---

## 6. Operações com séries temporais

| Função | O que faz | Exemplo |
|--------|-----------|---------|
| `abs()` | valor absoluto | `abs(sum:metric{...})` |
| `log2()` / `log10()` | log do valor | escala em gráfico |
| `cumsum()` | acumula desde o início do gráfico | `cumsum(sum:errors{...}.as_count())` |
| `integral()` | integra (área sob a curva) | `integral(sum:bytes{...}.as_count())` |
| `derivative()` | derivada (rate of change) | `derivative(avg:queue_depth{...})` |
| `diff()` | diferença ponto a ponto | velocidade de mudança |
| `per_second()` / `per_minute()` / `per_hour()` | mudança por unidade de tempo | `per_minute(sum:errors{...}.as_count())` |
| `dt()` | delta time entre pontos | utilitário |
| `hour_before()` / `day_before()` / `week_before()` | mesma série N tempo atrás (comparação) | `week_before(sum:hits{...}.as_rate())` |
| `ewma_3()` / `ewma_5()` / `ewma_10()` / `ewma_20()` | EWMA (Exponentially Weighted Moving Avg) — smoothing | `ewma_5(p99:trace.servlet.request.duration{...})` |
| `median_3()` / `median_5()` / `median_7()` / `median_9()` | mediana móvel — smoothing robusto a outliers | `median_5(...)` |
| `trend_line()` | tendência linear sobreposta | visualização |
| `piecewise_constant()` | linha constante por trechos | tendência simplificada |
| `robust_trend()` | tendência robusta a outliers | capacity planning |

---

## 7. Funções de agregação cross-série

### `top()` / `bottom()`

Mantém só as top-N séries.

```
top(sum:trace.http.request.hits{$env,$service}.as_rate() by {peer.service}, 10, 'mean', 'desc')
```

Parâmetros:
- query agrupada
- N (top quantos)
- aggregator (`mean`, `max`, `min`, `last`, `area`, `l2norm`)
- order (`desc`, `asc`)

### `cutoff_max()` / `cutoff_min()`

Limita valor para visualização (não muda dado).

```
cutoff_max(avg:jvm.cpu_load.process{...} * 100, 100)
```

---

## 8. Funções específicas de monitor

Disponíveis **dentro de queries de monitor**, não em dashboards:

### `count_nonzero()` / `count_not_null()`

Útil para "quantas séries tem dado nessa janela?".

```
count_nonzero(sum:trace.servlet.request.errors{$env,$service} by {task_arn}) < 3
```

→ "Tenho menos de 3 tasks reportando erros (todas estão saudáveis OU
todas estão mudas — investigar)".

### `default_zero()`

Trata séries sem dado como zero — útil para evitar `no_data` falso.

```
default_zero(sum:custom.metric{$env,$service}.as_count())
```

---

## 9. Fórmulas com múltiplas queries (formula editor)

Em dashboards e monitors modernos, prefira o **formula editor** sobre
queries inline:

```json
{
  "formulas": [
    { "formula": "errs / hits * 100", "alias": "Error rate %" }
  ],
  "queries": [
    { "name": "errs", "data_source": "metrics",
      "query": "sum:trace.servlet.request.errors{$env,$service}.as_count()" },
    { "name": "hits", "data_source": "metrics",
      "query": "sum:trace.servlet.request.hits{$env,$service}.as_count()" }
  ]
}
```

Vantagens:
- Cada query nomeada, reaproveitável.
- Fórmula legível: `errs / hits * 100`.
- Suporta funções inline: `clamp_min(errs / hits * 100, 0)`.

---

## 10. Sintaxe de tag filter

```
{env:prod}                       # AND implícito
{env:prod, service:api}          # AND
{env:prod, !env:canary}          # NOT
{env:(prod OR stg)}              # OR explícito
{env:prod, service:*api*}        # wildcard
{!resource_name:health*}         # exclusão com wildcard
{status_code:[200..299]}         # range (não funciona em todas as métricas)
```

⚠️ **`OR` precisa de parênteses** — sem eles é interpretado como nome
de tag.

---

## 11. Padrões de fórmula prontos (copy-paste)

### Error rate (%)

```
( sum:trace.<FRAMEWORK>.request.errors{$env,$service}.as_count()
  /
  sum:trace.<FRAMEWORK>.request.hits{$env,$service}.as_count() ) * 100
```

### Availability % (excluir 5xx)

```
( sum:trace.<FRAMEWORK>.request.hits{$env,$service,!http.status_code:5*}.as_count()
  /
  sum:trace.<FRAMEWORK>.request.hits{$env,$service}.as_count() ) * 100
```

### Latency só de sucesso (separar p99 de erro)

```
p99:trace.<FRAMEWORK>.request.duration{$env,$service,!http.status_code:5*} by {resource_name}
```

### Apdex manual (sem trace metric oficial)

```
( count:trace.<FRAMEWORK>.request.duration{$env,$service,duration:<0.5}.as_count()
  + 0.5 * count:trace.<FRAMEWORK>.request.duration{$env,$service,duration:[0.5..2]}.as_count() )
  /
  sum:trace.<FRAMEWORK>.request.hits{$env,$service}.as_count()
```

### Heap % (JVM)

```
avg:jvm.heap_memory{$env,$service} / avg:jvm.heap_memory_max{$env,$service} * 100
```

### CPU % (container)

```
avg:container.cpu.usage{$env,$service} / avg:container.cpu.limit{$env,$service} * 100
```

### Memory % (container, working_set — mais próximo do OOM real)

```
avg:container.memory.working_set{$env,$service} / avg:container.memory.limit{$env,$service} * 100
```

### Comparação com semana passada (deploy detection)

```
sum:trace.<FRAMEWORK>.request.errors{$env,$service}.as_count()
  -
week_before(sum:trace.<FRAMEWORK>.request.errors{$env,$service}.as_count())
```

### Burn rate fast (SLO 99.9% / 30d)

```
burn_rate("<slo_id>").over("1h").long_window("5m") > 14.4
```

`14.4` = burn rate que consome 2% do erro budget em 1h. Tabela
completa: https://docs.datadoghq.com/service_management/service_level_objectives/burn_rate/

| Tipo | Long window | Short window | Threshold | % do budget queimado |
|------|-------------|--------------|-----------|----------------------|
| Fast | 1h          | 5m           | 14.4      | 2% em 1h             |
| Mid  | 6h          | 30m          | 6         | 5% em 6h             |
| Slow | 24h         | 2h           | 3         | 10% em 24h           |

---

## 12. Armadilhas comuns

### `avg` de percentil

```
avg:p99:trace.servlet.request.duration{...}
```

Isso **não é** "média do p99 cross-host" — é fisicamente errado. Use
`p99:trace.servlet.request.duration{...}` que o Datadog computa
corretamente sobre a distribuição.

### Misturar `as_count` e `as_rate` na mesma fórmula

```
sum:errors{...}.as_count() / sum:hits{...}.as_rate()    # ERRADO
```

Resultado é em "erros / requisição-por-segundo", nada útil. Sempre
mesma unidade nos dois lados.

### `sum:metric.gauge`

`gauge` não soma cross-host — você quer `avg:` ou `max:` na maioria
dos casos. `sum:` em gauge é usado só quando faz sentido somar (ex:
`heap_memory` total cluster-wide).

### Threshold absoluto em métrica que varia com volume

```
sum:errors{...}.as_count() > 100    # quando há 100k req/s, 100 erros é nada
```

Use **%** quando o denominador (hits) varia. Use **absoluto** só quando
é evento raro (ex: deadlock, OOM).

### `by` sem agregação compatível

```
p99:trace.servlet.request.duration{...} by {task_arn}   # OK
sum:trace.servlet.request.duration{...} by {task_arn}   # erro semântico — duration é distribution
```

Distribution metrics aceitam `p50/p95/p99/avg/max`. Counts aceitam
`sum/count`. Veja https://docs.datadoghq.com/metrics/types/ para a tabela.

### `.as_count()` em métrica do tipo GAUGE

Não tem efeito — `.as_count()` só converte `RATE`/`COUNT`. Em `GAUGE`
o agregador (`avg`/`max`) é o que importa.

---

## 13. Onde consultar quando dúvida

1. **Função/sintaxe**: https://docs.datadoghq.com/dashboards/functions/
2. **Tipo de métrica**: https://docs.datadoghq.com/metrics/types/
3. **Sintaxe de tag**: https://docs.datadoghq.com/metrics/explorer/
4. **Monitor query syntax**: https://docs.datadoghq.com/monitors/configuration/
5. **Trace Analytics query**: https://docs.datadoghq.com/tracing/trace_explorer/query_syntax/
