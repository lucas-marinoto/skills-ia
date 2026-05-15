# Métricas Datadog — Integrações AWS

Recebidas via integração CloudWatch do Datadog. Granularidade típica
1 min, latência 2-5 min (use `evaluation_delay: 60-300` em monitors).

## Lambda

Referência: https://docs.datadoghq.com/integrations/amazon_lambda/

| Métrica | Sinal | O que mede |
|---------|-------|------------|
| `aws.lambda.invocations`               | Golden Traffic | número de invocações |
| `aws.lambda.errors`                    | Golden Errors  | invocações com erro |
| `aws.lambda.duration`                  | Golden Latency | duração média (use `.maximum` para pior caso) |
| `aws.lambda.duration.maximum`          | Golden Latency | pior duração no minuto |
| `aws.lambda.duration.p99`              | Golden Latency | p99 (Enhanced Metrics ou Lambda Insights) |
| `aws.lambda.throttles`                 | USE Saturation | invocações throttled (concurrency limit) |
| `aws.lambda.concurrent_executions`     | USE Utilization| concorrência atual |
| `aws.lambda.provisioned_concurrent_executions` | USE Util. | provisionada |
| `aws.lambda.provisioned_concurrency_utilization` | USE Util. | % de uso da provisioned |
| `aws.lambda.iterator_age`              | Golden Latency | (streams) idade da mensagem mais antiga |
| `aws.lambda.dead_letter_errors`        | Golden Errors  | falhas ao mandar pra DLQ |

### Cold start

Métricas do tracer Datadog para Lambda (Datadog Lambda Extension):

- `aws.lambda.enhanced.invocations`
- `aws.lambda.enhanced.duration`
- `aws.lambda.enhanced.init_duration` — **cold start** real
- `aws.lambda.enhanced.estimated_cost`
- `aws.lambda.enhanced.max_memory_used`

### Padrão Golden Signals para Lambda

```
# Errors %
( sum:aws.lambda.errors{$env,functionname:$function}.as_count()
  / sum:aws.lambda.invocations{$env,functionname:$function}.as_count() ) * 100

# Throttle rate (Saturation)
sum:aws.lambda.throttles{$env,functionname:$function}.as_rate()

# Duration p99 (via Enhanced Metrics)
p99:aws.lambda.enhanced.duration{$env,functionname:$function}

# Cold start frequency
sum:aws.lambda.enhanced.init_duration{$env,functionname:$function}.as_count()
```

---

## SQS

Referência: https://docs.datadoghq.com/integrations/amazon_sqs/

| Métrica | Sinal | O que mede |
|---------|-------|------------|
| `aws.sqs.number_of_messages_sent`      | Traffic         | produzidas |
| `aws.sqs.number_of_messages_received`  | Traffic         | consumidas (called by consumer) |
| `aws.sqs.number_of_messages_deleted`   | Traffic         | processadas com sucesso |
| `aws.sqs.approximate_number_of_messages_visible`     | USE Saturation | backlog na fila |
| `aws.sqs.approximate_number_of_messages_not_visible` | USE Util.      | em flight (sendo processada) |
| `aws.sqs.approximate_age_of_oldest_message` | Golden Latency | lag em segundos |

### Padrões

```
# Backlog crescente — Saturation
avg:aws.sqs.approximate_number_of_messages_visible{$env,queuename:$queue}

# Lag — quanto a mensagem mais antiga está esperando
avg:aws.sqs.approximate_age_of_oldest_message{$env,queuename:$queue}

# DLQ — qualquer mensagem aqui é incidente
avg:aws.sqs.approximate_number_of_messages_visible{$env,queuename:$queue-dlq} > 0
```

---

## RDS

Referência: https://docs.datadoghq.com/integrations/amazon_rds/

| Métrica | Sinal |
|---------|-------|
| `aws.rds.cpuutilization`              | USE Utilization |
| `aws.rds.freeable_memory`             | USE Utilization (inverso) |
| `aws.rds.database_connections`        | USE Saturation |
| `aws.rds.disk_queue_depth`            | USE Saturation |
| `aws.rds.read_iops` / `write_iops`    | USE Utilization |
| `aws.rds.read_latency` / `write_latency` | Golden Latency |
| `aws.rds.deadlocks`                   | USE Errors |
| `aws.rds.replica_lag`                 | Golden Latency (cluster) |
| `aws.rds.burst_balance`               | USE Saturation (gp2) |
| `aws.rds.cpucredit_balance`           | USE Saturation (t-class) |

---

## ALB / NLB

Referência: https://docs.datadoghq.com/integrations/amazon_elb/

| Métrica | Sinal |
|---------|-------|
| `aws.applicationelb.request_count`            | Traffic |
| `aws.applicationelb.target_response_time`     | Latency (use p95/p99) |
| `aws.applicationelb.httpcode_target_2xx`      | Traffic (ok) |
| `aws.applicationelb.httpcode_target_4xx`      | Errors (client) |
| `aws.applicationelb.httpcode_target_5xx`      | Errors (server) |
| `aws.applicationelb.httpcode_elb_5xx`         | Errors (LB) — distinto do app |
| `aws.applicationelb.healthy_host_count`       | USE Saturation |
| `aws.applicationelb.unhealthy_host_count`     | USE Errors |
| `aws.applicationelb.rejected_connection_count`| USE Saturation |

---

## DynamoDB

| Métrica | Sinal |
|---------|-------|
| `aws.dynamodb.successful_request_latency`        | Latency |
| `aws.dynamodb.throttled_requests`                | Saturation |
| `aws.dynamodb.user_errors` / `system_errors`     | Errors |
| `aws.dynamodb.consumed_read_capacity_units`      | Util. |
| `aws.dynamodb.consumed_write_capacity_units`     | Util. |

---

## S3

| Métrica | Sinal |
|---------|-------|
| `aws.s3.4xx_errors` / `5xx_errors`     | Errors |
| `aws.s3.first_byte_latency`            | Latency |
| `aws.s3.total_request_latency`         | Latency |
| `aws.s3.bucket_size_bytes`             | Util. (diário) |

---

## CloudFront

| Métrica | Sinal |
|---------|-------|
| `aws.cloudfront.requests`              | Traffic |
| `aws.cloudfront.4xx_error_rate`        | Errors (já em %) |
| `aws.cloudfront.5xx_error_rate`        | Errors |
| `aws.cloudfront.total_error_rate`      | Errors |

---

## API Gateway

| Métrica | Sinal |
|---------|-------|
| `aws.apigateway.count`                 | Traffic |
| `aws.apigateway.4xxerror`              | Errors |
| `aws.apigateway.5xxerror`              | Errors |
| `aws.apigateway.latency`               | Latency |
| `aws.apigateway.integration_latency`   | Latency (downstream) |

---

## Defaults para monitors AWS

- **`evaluation_delay`**: 60-180s (CloudWatch tem latência).
- **`new_host_delay`**: 300s em ambientes com autoscale.
- **`require_full_window: false`** em recursos efêmeros (Lambda,
  spot, Fargate).
- **Multi-alert por `functionname`** em Lambda, `queuename` em SQS,
  `dbinstanceidentifier` em RDS.
