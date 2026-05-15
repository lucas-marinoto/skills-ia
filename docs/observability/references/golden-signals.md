# Golden Signals, RED e USE — referência rápida

Frameworks que o agente Datadog usa para classificar **todo** widget e
monitor. Cada artefato gerado deve mapear-se a **um** destes.

---

## Four Golden Signals (Google SRE Book, cap. 6)

Aplicar para **serviços** (APIs, workers, consumers).

| Sinal       | O que mede                                  | Métricas típicas (Datadog) |
|-------------|---------------------------------------------|----------------------------|
| **Latency** | tempo para servir um request bem-sucedido (separe sucesso de falha — latência de erro polui o p99) | `trace.<framework>.request.duration` (p50/p95/p99); `aws.applicationelb.target_response_time` |
| **Traffic** | demanda — req/s, msg/s, conexões            | `trace.<framework>.request.hits.as_rate()`; `aws.applicationelb.request_count`; `aws.sqs.number_of_messages_received` |
| **Errors**  | rate de requests que falham (5xx, exceções, logical errors) | `trace.<framework>.request.errors`; `aws.applicationelb.httpcode_target_5xx`; logs com `status:error` |
| **Saturation** | quão "cheio" o serviço está — fila, threads, CPU como proxy de capacidade futura | `aws.ecs.cpuutilization`; pool de conexões DB; queue depth |

**Regras de ouro**:

- Latência: **sempre** percentis (nunca média). Mínimo p95; idealmente
  p50/p95/p99.
- Tráfego: dimensione em **rate** (`.as_rate()`), não em count cru
  agregado.
- Erros: sempre **percentual**, não absoluto (`errors/hits`).
- Saturação: dispara **antes** do hard failure (CPU 80% > 95%).

---

## RED Method (Tom Wilkie, Weaveworks)

Aplicar para **endpoints**, **dependências externas** e **serviços
request-driven**.

| Letra | Significado | Datadog |
|-------|-------------|---------|
| **R**ate    | requests por segundo  | `trace.<framework>.request.hits.as_rate()` by `resource_name` |
| **E**rrors  | requests com erro     | `trace.<framework>.request.errors` by `resource_name` |
| **D**uration| latência (percentis)  | `p95:trace.<framework>.request.duration` by `resource_name` |

Quando aplicar: visão por **rota/endpoint** (ex: `POST /posts`,
`GET /users/:id`), ou por **dependência externa** (`peer.service:meta-api`).

---

## USE Method (Brendan Gregg)

Aplicar para **recursos físicos / lógicos** (CPU, memória, disco, rede,
fila, pool de conexões).

| Letra | Significado | Exemplos |
|-------|-------------|----------|
| **U**tilization | % do tempo que o recurso está ocupado | `aws.ecs.cpuutilization`, `aws.rds.cpuutilization`, `aws.lambda.concurrent_executions / limit` |
| **S**aturation  | trabalho enfileirado / fila de espera | `aws.sqs.approximate_number_of_messages_visible`, `aws.rds.disk_queue_depth`, run queue do SO |
| **E**rrors      | erros do recurso em si | `aws.rds.deadlocks`, `aws.elb.httpcode_elb_5xx`, container OOMKilled events |

**Regras de ouro**:

- Utilization sem saturation engana — 100% CPU sem fila pode ser ótimo
  (recurso sendo aproveitado); 50% CPU com fila grande é problema.
- Errors do recurso ≠ errors do serviço. Distinguir: 5xx do LB (erro do
  recurso) vs 5xx do app (erro de negócio).

---

## Mapeamento por tipo de workload

### HTTP API síncrona (Express/Fastify/Django/Gin/...)

| Camada                | Framework | Sinal/Métrica |
|-----------------------|-----------|---------------|
| Serviço (overview)    | Golden    | Latency p99, Traffic rps, Error rate, Saturation (CPU/pool) |
| Endpoint individual   | RED       | hits/errors/duration `by {resource_name}` |
| Container/task        | USE       | `aws.ecs.cpuutilization`, `aws.ecs.memory_utilization` |
| LB                    | Golden    | `aws.applicationelb.target_response_time`, `httpcode_target_5xx` |
| DB                    | USE       | `aws.rds.cpuutilization`, `aws.rds.database_connections` |
| Dependências externas | RED       | spans com `peer.service:<x>` |

### Worker async (consumer de fila)

| Camada            | Sinal | Métrica |
|-------------------|-------|---------|
| Throughput        | Golden Traffic | `aws.sqs.number_of_messages_deleted` (msg processadas) |
| Erros             | Golden Errors  | `trace.<framework>.consumer.errors` ou DLQ count |
| Latência (lag)    | Golden Latency | `aws.sqs.approximate_age_of_oldest_message` |
| Saturação         | USE Saturation | `aws.sqs.approximate_number_of_messages_visible` (backlog) |
| Capacidade        | USE Util.      | `aws.ecs.cpuutilization` do worker |

### Batch / Cron

| O que medir            | Como (Datadog) |
|------------------------|----------------|
| Sucesso do job         | `datadog.event` ou check customizado `service_check` |
| Duração do job         | dogstatsd timing (`batch.<job>.duration`) |
| SLA temporal           | "rodou nas últimas 24h?" (`no_data` em `batch.<job>.last_run`) |
| Rows processadas       | `batch.<job>.processed_count` |
| Drift do schedule      | `batch.<job>.delay_seconds` |

---

## Anti-padrões (não fazer)

- **Médias em latência**. Use p50/p95/p99. Sempre.
- **Alerta em métrica de erros absolutos** quando volume oscila. Use
  **rate**.
- **Alertas sem janela de recuperação** — gera flap.
- **Saturation usando média de 15min** — saturação é instantânea, use
  janelas curtas (1-5min).
- **Misturar latência de sucesso com erro** em p99. Filtre
  `http.status_code:[200..399]` quando relevante.
- **Threshold único para prod e staging**. Multi-alert por `env`.

---

## Referência canônica

- Beyer et al., *Site Reliability Engineering* (Google), Cap. 6 "Monitoring Distributed Systems"
- Tom Wilkie, "The RED Method": https://www.weave.works/blog/the-red-method-key-metrics-for-microservices-architecture/
- Brendan Gregg, "The USE Method": https://www.brendangregg.com/usemethod.html
- Datadog docs sobre Four Golden Signals: https://www.datadoghq.com/blog/monitoring-101-investigation/
