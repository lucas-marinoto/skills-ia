# Perfis de Instrumentação — o que o Datadog consegue ver

> **Esta é a referência mais importante para o agente decidir quais
> métricas e queries usar.** Consulte sempre antes de gerar dashboard,
> monitor ou query.
>
> Registre o perfil ativo em `CONTEXT.md → §3 Instrumentação`.

---

## Perfis disponíveis

| ID | Nome | O que configura |
|----|------|-----------------|
| **A** | DD Java Agent nativo | `-javaagent:dd-java-agent.jar` no ENTRYPOINT |
| **B** | OTel → Datadog Exporter | OTel SDK/agent exportando via OTLP para DD Agent ou backend direto |
| **C** | OTel com DD Agent processando spans | `DD_TRACE_OTEL_ENABLED=true` no sidecar DD Agent |

> A lib interna `standalone` provavelmente encapsula Perfil B ou C.
> Confirme no bootstrap o que ela configura por baixo.

---

## Comparação detalhada

| Capacidade | Perfil A (DD Agent) | Perfil B (OTel-only) | Perfil C (OTel+DD) |
|-----------|--------------------|-----------------------|---------------------|
| APM trace metrics automáticos | ✅ `trace.servlet.request.*` | ⚠️ depende do OTel Metrics SDK separado | ✅ DD Agent gera a partir dos spans OTLP |
| JVM metrics (`jvm.*`) | ✅ via JMXFetch automático | ❌ não disponível (sem JMXFetch) | ❌ geralmente não (JMXFetch não roda por OTLP) |
| Métricas DB/Redis/cache (auto) | ✅ `trace.jdbc.*`, `trace.redis.*` | ❌ não (só se instrumentado manualmente via OTel API) | ⚠️ depende de ter spans JDBC no OTLP |
| Correlação infra ↔ trace | ✅ container/host ligado ao trace | ❌ não | ⚠️ parcial (o DD Agent vê o container, mas a ligação automática é fraca) |
| Correlação log ↔ trace | ✅ `dd.trace_id` injetado no MDC automaticamente | ❌ não (precisa OTel log appender configurado + tag mapping manual) | ⚠️ parcial |
| Tipo de span no trace explorer | `servlet`, `spring.handler`, `jdbc`, `redis`, etc | `http` / `internal` / `rpc` (OTel conventions) | similar ao OTel mas com enriquecimento DD |
| Service Map | ✅ completo (usa `peer.service` etc) | ⚠️ básico (só o que OTel auto-instrumentou) | ✅ bom |
| Namespace de métrica APM | `trace.<framework>.request.*` | `http.server.request.duration` (OTel semconv) ou ausente se não tiver Metrics SDK | `trace.*` (gerado pelo DD Agent a partir dos spans) |
| `resource_name` no APM | ✅ populado automaticamente por rota | ⚠️ `http.route` se disponível, senão `http.target` | ✅ mapeado pelo DD Agent |
| Container metrics | ✅ `container.*`, `aws.ecs.*` | ✅ `container.*`, `aws.ecs.*` | ✅ |
| Fargate CPU/mem | ✅ | ✅ | ✅ |
| Monitors baseados em APM metrics | ✅ nativo | ⚠️ só se Metrics SDK configurado | ✅ |
| Monitors baseados em Trace Analytics | ✅ | ✅ (caminho principal no perfil B) | ✅ |
| Monitors baseados em logs | ✅ | ✅ (via FireLens → CloudWatch Logs → DD Logs) | ✅ |
| dogstatsd customizado | ✅ (UDP para DD Agent) | ✅ (se DD Agent sidecar rodando) | ✅ |

---

## Perfil A — DD Java Agent (observabilidade completa)

### Como identificar
- `-javaagent:/path/dd-java-agent.jar` no `ENTRYPOINT`/`CMD` do container.
- `DD_TRACE_AGENT_URL` ou `DD_AGENT_HOST` apontando para o sidecar.
- `DD_LOGS_INJECTION=true` → `dd.trace_id` aparece nos logs.

### O que você consegue monitorar

**APM metrics (auto, sem configuração extra)**:
```
trace.servlet.request.hits          # total requests (Spring + todos Servlet)
trace.servlet.request.errors        # requests com erro
trace.servlet.request.duration      # latência (distribution → qualquer percentil)
trace.spring.handler.hits           # requests Spring MVC pós-routing
trace.spring.web.client.hits        # RestTemplate/WebClient outbound
trace.jdbc.statement.duration       # queries SQL por statement
trace.redis.command.duration        # comandos Redis
trace.http.client.duration          # OkHttp/Apache HttpClient genérico
```

**JVM metrics (auto via JMXFetch)**:
```
jvm.heap_memory               # heap usada
jvm.heap_memory_max           # heap máxima
jvm.gc.major_collection_time  # tempo em GC major
jvm.gc.minor_collection_count # frequência de GC minor
jvm.thread_count              # threads ativas
jvm.cpu_load.process          # CPU do processo JVM
jvm.os.open_file_descriptors  # file descriptors
```

**Correlações disponíveis**:
- Trace → container/host → logs (tudo no mesmo trace waterfall).
- Service Map com dependências reais detectadas automaticamente.

### Queries para Golden Signals

```
# Traffic
sum:trace.servlet.request.hits{$env,$service}.as_rate()

# Error rate
sum:trace.servlet.request.errors{$env,$service}.as_count() /
sum:trace.servlet.request.hits{$env,$service}.as_count() * 100

# Latency p99
p99:trace.servlet.request.duration{$env,$service} by {resource_name}

# Saturation JVM heap
avg:jvm.heap_memory{$env,$service} / avg:jvm.heap_memory_max{$env,$service} * 100
```

---

## Perfil B — OTel SDK/Agent exportando para Datadog (observabilidade limitada)

### Como identificar
- Nenhum `-javaagent:dd-java-agent.jar` no container.
- `OTEL_EXPORTER_OTLP_ENDPOINT` ou similar apontando para DD Agent porta 4317/4318, ou `OTEL_TRACES_EXPORTER=datadog`.
- No trace explorer: spans com `type:http`, `type:internal`. Sem `type:servlet`.
- No Metrics Explorer: `trace.servlet.*` ausente ou zero.
- JVM metrics: ausentes.

### O que você consegue monitorar

✅ **Sempre disponível**:
- **Container/Fargate**: `container.cpu.usage`, `container.memory.working_set`,
  `aws.ecs.cpuutilization`, `aws.ecs.service.running` etc.
- **Trace Analytics** (span-based queries): `@http.status_code:5*`,
  `@http.method:POST`, `@duration:>1s`, `@error:true` — pelo explorador
  de traces, **não como métrica**.

⚠️ **Disponível SE o time configurou OTel Metrics SDK** (não só traces):
```
http.server.request.duration   # latência (com exemplares)
http.server.request.count      # hits
http.client.request.duration   # client outbound
```
Confirmar em `CONTEXT.md` se OTel Metrics SDK está ativo.

❌ **Não disponível no perfil B**:
- `trace.servlet.*`, `trace.spring.*`, `trace.jdbc.*`, `trace.redis.*`
- `jvm.*` (sem JMXFetch)
- Correlação automática log ↔ trace (sem MDC injection)
- Infrastructure correlation (sem DD Agent ligando container → trace)
- `resource_name` por rota (pode aparecer como `http.target` genérico)

### Estratégia no Perfil B

**Para monitors de error rate → use log-based monitor** (mais confiável que span-based):
```
# Monitor baseado em log (via FireLens → Datadog Logs)
logs(service:$service AND status:error).rollup("count").last("10m") > 50
```

**Para latência → use Trace Analytics monitor** (sem percentis reais — usa média/max):
```
# Não há p99 de métrica — use Trace Analytics se disponível,
# ou custom metric via dogstatsd na app
avg(last_5m):p99:trace.web.request.duration{$env,$service} > 1
# NOTE: este p99 só existe se DD Agent gerou métricas a partir dos spans
```

**Para tráfego → use logs ou custom metric**:
```
# Opção A: log count por minuto (se FireLens ativo)
logs(service:$service AND http.method:*).rollup("count").last("1m")

# Opção B: custom metric dogstatsd na app (recomendado para garantia)
sum:app.<service>.requests.count{$env,$service}.as_rate()
```

**Para JVM → não existe → sugerir migração ou custom metric**:
Opções ao usuário:
1. Adicionar `DD_DOGSTATSD_NON_LOCAL_TRAFFIC=true` ao sidecar e emitir
   `jvm.heap_used` via Micrometer → dogstatsd.
2. Migrar para dd-java-agent (Perfil A) para ter JVM grátis.

### Template de dashboard para Perfil B

Grupos diferentes do Perfil A:

1. **[Golden: Traffic/Errors]** via logs (FireLens) — mais confiável.
2. **[Golden: Latency]** via Trace Analytics ou custom metric.
3. **[USE] Fargate/Container** — igual ao Perfil A (sempre disponível).
4. **[Dados ausentes]** — widget de notas explicando o que falta e
   como habilitar.

---

## Perfil C — OTel com DD_TRACE_OTEL_ENABLED=true

### Como identificar
- `DD_TRACE_OTEL_ENABLED=true` no sidecar DD Agent.
- `-javaagent:opentelemetry-javaagent.jar` (ou lib standalone) na app.
- DD Agent recebe spans OTLP e os processa.
- No trace explorer: spans aparecem com enriquecimento DD (tags `_dd.*`).
- APM metrics podem existir (`trace.web.request.*`) geradas pelo DD Agent.

### O que você consegue monitorar

Mais que Perfil B, menos que Perfil A:

✅ APM metrics geradas pelo DD Agent a partir de spans OTLP:
- `trace.web.request.hits`, `trace.web.request.errors`,
  `trace.web.request.duration`
- Mas: namespace menos granular que no Perfil A.

✅ Infrastructure correlation: DD Agent vê o container onde roda.

⚠️ JVM: ainda não disponível (JMXFetch não é acionado por OTLP).

⚠️ Log injection: parcial — DD Agent pode injetar se configurado, mas
  depende de como a lib standalone propaga o contexto.

### Queries para Perfil C

```
# APM (gerado pelo DD Agent a partir dos spans)
sum:trace.web.request.hits{$env,$service}.as_rate()
sum:trace.web.request.errors{$env,$service}.as_count()
p99:trace.web.request.duration{$env,$service}

# Container (igual a todos os perfis)
avg:container.cpu.usage{$env,$service} / avg:container.cpu.limit{$env,$service} * 100
```

---

## Como o agente decide qual perfil usar

1. Ler `CONTEXT.md → §3 Instrumentação → perfil registrado`.
2. Se não registrado → `/dd-bootstrap` pergunta e registra.
3. Antes de gerar qualquer query de APM metric → verificar se é
   Perfil A/C (onde existe) ou B (onde não existe).
4. No Perfil B → gerar queries baseadas em logs ou Trace Analytics,
   **nunca** `trace.servlet.*` sem confirmar que existe.
5. **Sempre validar** no Metrics Explorer se a métrica realmente chega
   antes de criar monitor de longa duração.

---

## Como saber qual perfil está ativo hoje (diagnóstico rápido)

1. Acesse Datadog → Metrics Explorer.
2. Busque `trace.servlet.request.hits` com `service:<seu-service>`.
   - Tem dado → Perfil A ou C.
   - Zero / não aparece → Perfil B.
3. Busque `jvm.heap_memory` com `service:<seu-service>`.
   - Tem dado → Perfil A.
   - Zero → Perfil B ou C.
4. No Trace Explorer, abra um span e veja o campo `type`:
   - `type:servlet` ou `type:spring` → Perfil A.
   - `type:http` e `type:internal` → Perfil B ou C.

---

## Recomendação de migração

Se você está no **Perfil B** e quer observabilidade completa:

- **Caminho recomendado**: adicionar `dd-java-agent.jar` no container
  da app (Perfil A puro) ou ativar `DD_TRACE_OTEL_ENABLED=true` no
  sidecar + manter OTel (Perfil C).
- **Risco de double-tracing** (B + A rodando juntos): ver
  `metrics-java-jvm.md → Cenário 3`.
- **Esta decisão impacta a task definition** — a skill não modifica a
  task definition, mas pode descrever a mudança necessária para o time
  de infra aplicar.
