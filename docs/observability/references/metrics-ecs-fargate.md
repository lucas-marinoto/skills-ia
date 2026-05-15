# Métricas Datadog — ECS Fargate & ECS EC2

Referência oficial: https://docs.datadoghq.com/integrations/ecs_fargate/
                    https://docs.datadoghq.com/integrations/amazon_ecs/

## Quais métricas existem (e quando usar cada)

Existem **três fontes** de métricas para workloads ECS, e elas medem
coisas diferentes. Não misture sem saber qual é qual.

### 1. `ecs.fargate.*` — Datadog Agent rodando como sidecar/daemon

Cardinalidade alta (por task/container), granularidade ~10s. Use quando
quiser visão **dentro** do container.

| Métrica | Unidade | O que mede | Sinal SRE |
|---------|---------|------------|-----------|
| `ecs.fargate.cpu.user`           | % nanocores | CPU em userspace          | USE Utilization |
| `ecs.fargate.cpu.system`         | % nanocores | CPU em syscalls           | USE Utilization |
| `ecs.fargate.cpu.percent`        | %           | CPU total (user+system)   | USE Utilization |
| `ecs.fargate.mem.usage`          | bytes       | memória usada total       | USE Utilization |
| `ecs.fargate.mem.rss`            | bytes       | RSS (resident set)        | USE Utilization |
| `ecs.fargate.mem.cache`          | bytes       | page cache                | (informativo) |
| `ecs.fargate.mem.limit`          | bytes       | limite definido na task   | (denom. p/ %) |
| `ecs.fargate.io.read_bytes`      | bytes       | disco read                | USE Saturation |
| `ecs.fargate.io.write_bytes`     | bytes       | disco write               | USE Saturation |
| `ecs.fargate.net.rcvd`           | bytes       | rede recebida             | USE Utilization |
| `ecs.fargate.net.sent`           | bytes       | rede enviada              | USE Utilization |

Para **% real de memória** num dashboard:

```
avg:ecs.fargate.mem.usage{$service} / avg:ecs.fargate.mem.limit{$service} * 100
```

### 2. `container.*` — métricas unificadas (Docker, containerd, ECS, K8s)

Datadog Agent ≥ 7.27. Funciona em qualquer runtime de container —
preferencial se você precisa de queries que valem para K8s **e** ECS.

| Métrica | Unidade | O que mede |
|---------|---------|------------|
| `container.cpu.usage`            | nanosegundos | total de CPU consumida |
| `container.cpu.user`             | nanosegundos | CPU em user |
| `container.cpu.system`           | nanosegundos | CPU em system |
| `container.cpu.throttled`        | nanosegundos | CPU **throttled** (limite atingido) — **importante p/ saturation** |
| `container.cpu.limit`            | nanocores    | limite |
| `container.memory.usage`         | bytes        | mem total |
| `container.memory.rss`           | bytes        | RSS |
| `container.memory.working_set`   | bytes        | working set (mais próximo do que K8s usa p/ OOM) |
| `container.memory.limit`         | bytes        | limit |
| `container.memory.cache`         | bytes        | page cache |
| `container.net.received_bytes`   | bytes        | rede in |
| `container.net.sent_bytes`       | bytes        | rede out |
| `container.uptime`               | segundos     | tempo desde start (detecta restart loop) |
| `container.restarts`             | count        | restarts (K8s) |

**Sinal USE Saturation** importante: `container.cpu.throttled` — se > 0
e CPU não está em 100%, é porque o **cgroup limit** está estrangulando.

### 3. `aws.ecs.*` — métricas via CloudWatch (integração AWS)

Granularidade de 1 min, vista do **serviço/cluster** (não da task).
Use para visão de **plataforma**.

| Métrica | Unidade | O que mede |
|---------|---------|------------|
| `aws.ecs.cpuutilization`           | %     | CPU média do serviço/cluster |
| `aws.ecs.memory_utilization`       | %     | mem média do serviço/cluster |
| `aws.ecs.service.running`          | count | tasks running |
| `aws.ecs.service.desired`          | count | tasks desejadas |
| `aws.ecs.service.pending`          | count | tasks pending (problema se > 0 prolongado) |
| `aws.ecs.containerinsights.*`      | vários| se Container Insights habilitado |
| `aws.ecs.containerinsights.task_count` | count | total tasks |
| `aws.ecs.containerinsights.deployment_count` | count | deploys em andamento |

**Atenção**: `aws.ecs.cpuutilization` tem `evaluation_delay` ≥ 60s
recomendado em monitors (latência da integração CloudWatch).

---

## Padrões USE prontos

### CPU Utilization + Saturation (Fargate)

```
# Utilization
avg:container.cpu.usage{$service,$env} / avg:container.cpu.limit{$service,$env} * 100
```

```
# Saturation — throttling (USE Saturation real)
avg:container.cpu.throttled{$service,$env}.as_rate()
```

### Memory Utilization

```
avg:container.memory.working_set{$service,$env}
/
avg:container.memory.limit{$service,$env}
* 100
```

### Task health

```
# Desired vs Running — gera evento se diverge > 1min
abs(
  avg:aws.ecs.service.desired{$service,$env}
  -
  avg:aws.ecs.service.running{$service,$env}
) > 0
```

---

## Tags importantes para queries

- `task_family` — nome da Task Definition
- `task_version` — revisão da task def
- `task_arn`, `container_id`, `container_name`
- `cluster_name`, `region`, `availability-zone`
- `ecs_container_name`, `image_name`, `image_tag`

Se a sua tag `service:` não está chegando, verifique se o **autodiscovery
do Agent** está configurado com `DD_DOCKER_LABELS_AS_TAGS` /
`DD_CONTAINER_LABELS_AS_TAGS` e se a task def tem
`dockerLabels: {com.datadoghq.tags.service: "..."}`.

---

## Defaults recomendados para monitors

| Monitor | Threshold default | Janela | Recovery | Notas |
|---------|-------------------|--------|----------|-------|
| CPU Util > X% | 80% (warn) / 90% (crit) | 10m | 15m | Antes do autoscale falhar |
| Mem Util > X% | 80% / 90%               | 10m | 15m | working_set, não RSS puro |
| CPU Throttled > 0 sustentado | qualquer valor > 0 por 10m | 10m | 5m | Saturation real |
| Running < Desired | diff ≥ 1 | 5m | 5m | `evaluation_delay: 120` |
| Pending > 0 | 0 | 5m sustentado | 5m | Indica falha de placement |
| OOMKilled events | count > 0 | 5m | n/a | Via log monitor ou event monitor |

Todos os defaults presumem que **não há SLO ainda**. Quando houver SLO,
derivar threshold do error budget.
