# Métricas Datadog — AWS Fargate (via CloudWatch)

> **Fonte canônica**: https://docs.datadoghq.com/integrations/aws-fargate/
>
> Esta referência cobre o caminho **CloudWatch → Datadog AWS Integration**.
> Para o caminho **DD Agent sidecar** (métricas `ecs.fargate.*` /
> `container.*`), veja `metrics-ecs-fargate.md`.
>
> Os dois caminhos podem coexistir — escolher por intenção:
> - **DD Agent sidecar** → granularidade ~10s, métricas dentro do
>   container, autodiscovery, traces APM.
> - **CloudWatch integration** → granularidade 1min, visão de
>   plataforma AWS, sem precisar de sidecar.

---

## Duas fontes, três caminhos

### Caminho A — CloudWatch padrão (sem Container Insights)

Métricas básicas de serviço/cluster ECS via integração AWS Datadog.

| Métrica                              | Sinal SRE         | O que mede                          |
|--------------------------------------|-------------------|-------------------------------------|
| `aws.ecs.cpuutilization`             | USE Utilization   | CPU média do serviço (%)            |
| `aws.ecs.memory_utilization`         | USE Utilization   | memória média do serviço (%)        |
| `aws.ecs.service.running`            | USE Saturation    | tasks running                       |
| `aws.ecs.service.desired`            | USE Saturation    | tasks desejadas                     |
| `aws.ecs.service.pending`            | USE Errors        | pending — problema se >0 prolongado |
| `aws.ecs.cluster_*`                  | USE               | métricas a nível de cluster         |

⚠️ **Granularidade default**: 1 minuto. Datadog evaluation_delay
recomendado em monitors: **60-180s**.

### Caminho B — CloudWatch Container Insights

Requer ativar Container Insights no cluster ECS. Métricas mais ricas:

| Métrica                                              | Sinal             | O que mede                  |
|------------------------------------------------------|-------------------|-----------------------------|
| `aws.ecs.containerinsights.cpu_utilized`             | USE Utilization   | vCPU usado pela task        |
| `aws.ecs.containerinsights.cpu_reserved`             | USE Util.         | vCPU reservado              |
| `aws.ecs.containerinsights.memory_utilized`          | USE Util.         | MiB usado                   |
| `aws.ecs.containerinsights.memory_reserved`          | USE Util.         | MiB reservado               |
| `aws.ecs.containerinsights.network_rx_bytes`         | USE Util.         | rede in                     |
| `aws.ecs.containerinsights.network_tx_bytes`         | USE Util.         | rede out                    |
| `aws.ecs.containerinsights.storage_read_bytes`       | USE Util.         | disco read                  |
| `aws.ecs.containerinsights.storage_write_bytes`      | USE Util.         | disco write                 |
| `aws.ecs.containerinsights.task_count`               | USE Saturation    | total tasks                 |
| `aws.ecs.containerinsights.running_task_count`       | USE Saturation    | tasks running               |
| `aws.ecs.containerinsights.pending_task_count`       | USE Errors        | tasks pending               |
| `aws.ecs.containerinsights.deployment_count`         | (info)            | deploys em andamento        |
| `aws.ecs.containerinsights.service_count`            | (info)            | serviços                    |
| `aws.ecs.containerinsights.desired_task_count`       | USE Saturation    | desejadas                   |

Custo: Container Insights tem custo separado da AWS — confirme com
FinOps antes de habilitar em todos os clusters.

### Caminho C — DD Agent como sidecar (mais granular)

Métricas `ecs.fargate.*` e `container.*` (10s, visão do container).
Coberto em `metrics-ecs-fargate.md`. Resumo:

- `ecs.fargate.cpu.percent`, `ecs.fargate.mem.usage`
- `container.cpu.usage`, `container.cpu.throttled`,
  `container.memory.working_set`

---

## Setup da integração AWS Fargate (CloudWatch)

Fonte: https://docs.datadoghq.com/integrations/aws-fargate/

### Passos resumidos

1. **Integração AWS** habilitada na conta — Datadog UI → Integrations →
   AWS → adicionar conta via role IAM.
2. **Métricas habilitadas** em ECS na integração AWS (toggle "ECS").
3. **Container Insights** (opcional, ativa caminho B): habilitar no
   cluster ECS via AWS CLI:
   ```bash
   aws ecs update-cluster-settings \
     --cluster <cluster-name> \
     --settings name=containerInsights,value=enabled
   ```
4. **Permissões IAM** mínimas (datadog role): `ecs:Describe*`,
   `ecs:List*`, `cloudwatch:Get*`, `cloudwatch:List*`.

### Tags que chegam automaticamente

- `account_id`, `region`, `availability-zone`
- `cluster_name`, `service_name`, `task_definition_family`
- Tags AWS aplicadas a recursos (se "Collect custom tags" estiver ON)

⚠️ **Custom tags** dependem de `EC2 / ECS Collect Custom Tags` na
integração AWS — verificar antes.

---

## Quando usar cada caminho

| Caso | Recomendado |
|------|-------------|
| Tem DD Agent sidecar funcionando | C (mais granular, traces correlation) |
| Precisa de visão multi-cluster/multi-conta | A ou B (CloudWatch integra todas as contas) |
| Não quer rodar sidecar | A ou B |
| Precisa monitorar `pending_task_count` cluster-wide | B (Container Insights) |
| Custo extra de Container Insights inaceitável | A |
| Quer monitor multi-region | A ou B (CloudWatch é o caminho natural) |

---

## Padrões de query prontos

### USE Method para Fargate via CloudWatch (Caminho A)

**Utilization — CPU**:
```
avg:aws.ecs.cpuutilization{$env,servicename:$service}
```

**Utilization — Memória**:
```
avg:aws.ecs.memory_utilization{$env,servicename:$service}
```

**Saturation — task count vs desired**:
```
( avg:aws.ecs.service.desired{$env,servicename:$service}
  - avg:aws.ecs.service.running{$env,servicename:$service} )
```

> Valor > 0 sustentado por 5min = problema de placement
> (CPU/mem indisponível, falta de IP no VPC, etc).

**Saturation — pending**:
```
max:aws.ecs.service.pending{$env,servicename:$service}
```

### USE Method via Container Insights (Caminho B)

**CPU % da task em relação ao reservado**:
```
( avg:aws.ecs.containerinsights.cpu_utilized{$env,servicename:$service}
  / avg:aws.ecs.containerinsights.cpu_reserved{$env,servicename:$service} ) * 100
```

**Memória % da task**:
```
( avg:aws.ecs.containerinsights.memory_utilized{$env,servicename:$service}
  / avg:aws.ecs.containerinsights.memory_reserved{$env,servicename:$service} ) * 100
```

---

## Monitors recomendados (defaults — Caminho A/B)

| Monitor | Threshold default | Janela | `evaluation_delay` | Notas |
|---------|-------------------|--------|-------------------|-------|
| CPU > X% (serviço) | 80% warn / 90% crit | 10m | 120s | Antes do autoscale falhar |
| Memória > X% | 80% / 90% | 10m | 120s | Container Insights tem dado mais limpo que CW padrão |
| `running < desired` | diff ≥ 1 | 5m sustentado | 60-120s | task perdida ou falhou |
| `pending > 0` | 0 | 5m sustentado | 60s | Indica falha de placement |
| `deployment_count > 0` por muito tempo | 0 | 30m sustentado | 60s | Deploy travado |

Todos os defaults assumem **sem SLO declarado**. Com SLO, derivar do
error budget.

---

## Multi-alert recomendado

```
avg(last_10m):avg:aws.ecs.cpuutilization{env:prod} by {servicename} > 80
```

→ alerta por **`servicename`** (cada serviço dispara independentemente).
**Evite** alerta agregado cross-serviço.

---

## Pitfalls específicos do CloudWatch

- **Latência da integração**: CloudWatch → Datadog tem ~2-5min de
  delay. Sempre `evaluation_delay: 60-300` em monitors críticos para
  evitar falsos alertas de "queda" que são só atraso da ingestão.
- **`new_host_delay`**: ambientes com autoscale ou Fargate Spot
  recriam tasks frequentemente. Use 300s (5min) para dar tempo do
  DD coletar antes de alertar.
- **`require_full_window: false`** em recursos efêmeros (tasks
  Fargate, Spot) — senão o monitor entra em estado `no_data`
  quando uma task é recriada.
- **Granularidade vs custo**: Container Insights tem custo. Avalie
  se Caminho A é suficiente antes de habilitar B.
- **Custom tags AWS não vêm sem configuração**: confirme em
  Integrations → AWS → "Collect custom tags from ECS".

---

## Quando consultar a fonte oficial

Antes de:

- Adicionar métrica `aws.ecs.containerinsights.*` que **não esteja**
  nesta tabela → `fetch` https://docs.datadoghq.com/integrations/aws-fargate/
  e cite.
- Configurar IAM role customizada → `fetch`
  https://docs.datadoghq.com/integrations/amazon_web_services/#installation
- Investigar gap entre métrica esperada e ausência no Datadog →
  conferir se Container Insights está ON, role tem permissão,
  e métrica está habilitada na integração.
