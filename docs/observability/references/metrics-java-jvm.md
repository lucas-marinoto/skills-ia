# Métricas Datadog — JVM, dd-java-agent e OpenTelemetry → Datadog

Referência oficial:
- dd-java-agent: https://docs.datadoghq.com/tracing/trace_collection/library_config/java/
- JVM metrics: https://docs.datadoghq.com/tracing/metrics/runtime_metrics/java/
- OTel + DD: https://docs.datadoghq.com/opentelemetry/

> **Antes de gerar query**: confirme em `CONTEXT.md` qual é a fonte
> oficial dos traces — dd-java-agent, OTel, ou ambos. O namespace
> muda completamente.

---

## Cenário 1 — `dd-java-agent.jar` é o tracer oficial

Métricas chegam no formato "Datadog nativo".

### APM por serviço

| Métrica | O que mede |
|---------|------------|
| `trace.servlet.request.hits`             | requests servlet (qualquer Servlet 3+) |
| `trace.servlet.request.errors`           | requests com erro |
| `trace.servlet.request.duration`         | latência (distribution) |
| `trace.spring.handler.hits`              | requests Spring MVC (após routing) |
| `trace.spring.handler.errors`            |  |
| `trace.spring.handler.duration`          |  |
| `trace.spring.web.client.hits`           | RestTemplate / WebClient outbound |
| `trace.spring.web.client.errors`         |  |
| `trace.spring.web.client.duration`       |  |
| `trace.jms.consume.*` / `trace.jms.produce.*` | JMS / SQS via JMS |
| `trace.kafka.consume.*` / `trace.kafka.produce.*` | Kafka |
| `trace.aws.http.*`                       | AWS SDK calls |
| `trace.jdbc.*`                           | queries JDBC |
| `trace.redis.command.*`                  | Redis |
| `trace.mongo.client.*`                   | MongoDB |
| `trace.http.client.*`                    | OkHttp / Apache HttpClient genéricos |

Para uma **API Spring Boot HTTP**, a métrica canônica é:

```
sum:trace.servlet.request.hits{$env,$service}.as_rate()
sum:trace.servlet.request.errors{$env,$service}.as_count() / sum:trace.servlet.request.hits{$env,$service}.as_count() * 100
p99:trace.servlet.request.duration{$env,$service} by {resource_name}
```

> **Atenção**: `trace.spring.handler.*` existe e é mais específico,
> mas só captura requests que passaram pelo `DispatcherServlet` com
> handler resolvido. Para visão **borda** (incluindo 404 sem handler,
> filtros que cortam antes), prefira `trace.servlet.request.*`.

### Runtime metrics da JVM (`jvm.*`)

Geradas pelo dd-java-agent quando `dd.jmxfetch.enabled=true` (default).

| Métrica                            | Sinal SRE       | O que mede |
|------------------------------------|------------------|------------|
| `jvm.heap_memory`                  | USE Utilization  | heap usada |
| `jvm.heap_memory_committed`        | USE Utilization  | heap committed |
| `jvm.heap_memory_max`              | USE Utilization  | heap max |
| `jvm.heap_memory_init`             | (info)           | heap inicial |
| `jvm.non_heap_memory`              | USE Utilization  | metaspace etc |
| `jvm.gc.old_gen_size`              | USE Util.        | old gen ocupado |
| `jvm.gc.eden_size`                 | USE Util.        | eden |
| `jvm.gc.survivor_size`             | USE Util.        | survivor |
| `jvm.gc.minor_collection_count`    | USE Util.        | GC minor |
| `jvm.gc.minor_collection_time`     | Golden Latency   | tempo gasto em GC minor |
| `jvm.gc.major_collection_count`    | USE Util.        | GC major (full) |
| `jvm.gc.major_collection_time`     | Golden Latency   | tempo em GC major |
| `jvm.thread_count`                 | USE Saturation   | threads ativas |
| `jvm.thread_count.daemon`          | USE Saturation   | daemon threads |
| `jvm.loaded_classes`               | USE Util.        | classes carregadas |
| `jvm.cpu_load.system`              | USE Util.        | CPU do SO |
| `jvm.cpu_load.process`             | USE Util.        | CPU do processo JVM |
| `jvm.os.open_file_descriptors`     | USE Saturation   | FDs abertos |
| `jvm.buffer_pool.direct.used`      | USE Util.        | direct memory |
| `jvm.buffer_pool.mapped.used`      | USE Util.        | mapped memory |

**Heap % usada** (sempre relativo, nunca absoluto):

```
avg:jvm.heap_memory{$env,$service} / avg:jvm.heap_memory_max{$env,$service} * 100
```

**Tempo gasto em GC** como % do tempo total (saturação real):

```
avg:jvm.gc.major_collection_time{$env,$service}.as_rate() * 100
```

> Valor > 5% = GC pressure significativa. > 10% = problema sério
> (subir heap ou trocar collector).

---

## Cenário 2 — OpenTelemetry é o tracer oficial (sem dd-java-agent)

Métricas chegam via OTel Collector com Datadog Exporter, ou via OTLP
direto para Datadog Agent.

### Mapeamento de métricas APM

A partir do OTel Java agent / instrumentação, o que chega no Datadog
depende da configuração do exporter. **Dois cenários comuns**:

#### 2.a — Exporter Datadog com **trace metrics conversion**

O DD Exporter calcula trace metrics no formato Datadog a partir dos
spans OTLP. Você consulta com o **mesmo namespace** do dd-java-agent
(`trace.servlet.request.*`, etc) — funcional para dashboards já
prontos.

#### 2.b — Exporter Datadog em modo "OTel-native"

Métricas mantêm o namespace OTLP. Você consulta:

| OTel metric                          | Equivalente DD-agent             |
|--------------------------------------|----------------------------------|
| `http.server.request.duration`       | `trace.servlet.request.duration` |
| `http.server.request.count`          | `trace.servlet.request.hits`     |
| `http.client.request.duration`       | `trace.http.client.duration`     |
| `db.client.operation.duration`       | `trace.jdbc.statement.duration`  |
| `messaging.process.duration`         | `trace.kafka.consume.duration`   |

Confirme no Datadog **Metrics Explorer** qual namespace está realmente
chegando antes de gerar queries.

### JVM via OTel

Se a app usa OTel **runtime instrumentation** (`opentelemetry-instrumentation-runtime-telemetry-java*`),
as métricas chegam como:

| OTel metric                  | Equivalente dd-agent           |
|------------------------------|--------------------------------|
| `jvm.memory.used`            | `jvm.heap_memory`              |
| `jvm.memory.limit`           | `jvm.heap_memory_max`          |
| `jvm.gc.duration`            | `jvm.gc.major_collection_time` |
| `jvm.thread.count`           | `jvm.thread_count`             |
| `jvm.cpu.recent_utilization` | `jvm.cpu_load.process`         |

---

## Cenário 3 — Ambos rodando juntos (double-tracing)

**Risco**: contagem dobrada de hits, error rate inflado, latência
distorcida (span pai duplicado).

### Como identificar

No Datadog Metrics Explorer, abra `sum:trace.servlet.request.hits` por
`runtime-id`:

- Se houver 2 `runtime-id` distintos para o mesmo `pid`/container →
  double-tracing.
- Tags `_dd.agent.psr` e `otel.library.name` aparecendo juntas no
  mesmo span → confirmação.

### Como desambiguar (a app deve escolher uma)

Opções a documentar em `CONTEXT.md`:

- **DD agent como source-of-truth**: desabilitar export OTel ou
  filtrar no Collector para não duplicar.
- **OTel como source-of-truth**: rodar **só** o OTel Java agent;
  remover `dd-java-agent.jar` do `-javaagent`.
- **Coexistência intencional** (raro): OTel para spans
  customizados via API, DD agent para auto-instrumentation.
  Documentar **explicitamente** quais métricas vêm de cada e por
  qual tag diferenciar.

### Queries com filtro de desambiguação

Se o time decidiu DD agent como oficial mas o OTel não foi
desligado ainda:

```
# Só métricas vindas do DD agent
sum:trace.servlet.request.hits{$env,$service,!otel.library.name:*}.as_rate()
```

---

## Métricas customizadas (qualquer cenário)

### Via dogstatsd (`com.datadoghq:java-dogstatsd-client`)

App envia para UDP do DD Agent. Métrica nomeada pelo dev:

```java
StatsDClient stats = new NonBlockingStatsDClient("app", "localhost", 8125);
stats.count("posts.published", 1, "platform:meta", "result:success");
```

→ aparece como `app.posts.published`.

### Via Micrometer

```java
MeterRegistry registry; // injetado, datadog-registry ou statsd-registry
registry.counter("posts.published", "platform", "meta", "result", "success").increment();
```

### Via OTel API

```java
LongCounter counter = meter.counterBuilder("posts.published").build();
counter.add(1, Attributes.of(stringKey("platform"), "meta"));
```

→ chega como `posts.published` (sem prefixo) ou prefixado por
`OTEL_METRIC_PREFIX`.

**Boa prática**: prefixar com nome do serviço (`<service>.posts.published`)
para evitar colisão entre apps.

---

## Defaults recomendados para monitors JVM

| Monitor | Threshold default | Janela | Notas |
|---------|-------------------|--------|-------|
| Heap > 85% sustentado | 85% crit, 75% warn | 10m | derivar do tamanho real do heap |
| GC major time > 10% | 10% crit, 5% warn | 10m | indicação de pressure |
| Thread count > N | depende do app (default 200) | 5m | spike pode indicar deadlock/leak |
| File descriptors > 80% do limit | 80% | 5m | `jvm.os.open_file_descriptors / limit` |
| App restart (`jvm.uptime` queda) | qualquer | 1m | restart inesperado |

---

## Pitfalls específicos do mundo Java/Gradle

- **`@Async` no Spring**: spans podem ficar órfãos se a propagação
  de contexto não estiver configurada. Reporte se ver
  `trace.servlet.request.hits` ≠ throughput esperado.
- **WebFlux / reactive**: cuidado, latência reativa não é
  `trace.servlet.request.duration` — é
  `trace.netty.request.duration` ou
  `trace.spring.webflux.handler.duration`.
- **Filtros antes do dispatcher**: se app usa filtros de auth/rate
  limit que retornam 401/429 sem chegar no controller, isso pode
  não aparecer em `trace.spring.handler.*`. Use
  `trace.servlet.request.*` para visão completa.
- **`@Scheduled`**: jobs cron in-process. Spans aparecem como
  `trace.scheduled.invocation.*` no DD agent. Para SLA temporal,
  monitor de `no_data` em métrica customizada do job é melhor.
