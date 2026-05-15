# Knowledge Base Index — Documentação Oficial Datadog

> **Esta é a fonte da verdade**. Antes de inventar nome de métrica,
> função ou padrão, **consulte a URL canônica** abaixo.
>
> O agente Datadog **deve** seguir a [Consult Source Policy](#consult-source-policy)
> e citar a URL fonte ao introduzir qualquer métrica/função que não
> esteja explicitamente no catálogo curado deste repo.

---

## Consult Source Policy

Hierarquia de decisão antes de gerar uma query, monitor ou widget:

1. **Métrica/função listada nas referências curadas** (este diretório)
   → use direto, sem fetch (já validada manualmente).
2. **Métrica/função NÃO listada, ou comportamento não-óbvio**
   (ex: thresholds default de `anomalies`, granularidade de uma métrica
   AWS, qual `evaluation_delay` recomendado por tipo) →
   **`fetch` da URL canônica antes de gerar** e cite a fonte na resposta.
3. **Discrepância entre referência local e doc oficial** → doc oficial
   ganha. Atualize a referência local depois e marque como
   `# TODO: validar contra <URL>`.

Quando citar fonte na resposta:

```
> Métrica: aws.fargate.cpu.user
> Fonte: https://docs.datadoghq.com/integrations/aws-fargate/
> Unidade: % do limite alocado à task
```

Não cite documentação para métricas triviais já cobertas localmente
(seria ruído).

---

## Mapa de URLs canônicas por tema

### 🏗️ Integrações de Infraestrutura

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **AWS Fargate** (via CloudWatch / Container Insights) | https://docs.datadoghq.com/integrations/aws-fargate/ | métricas `aws.fargate.*`, setup CloudWatch, comparação com DD Agent |
| **ECS Fargate** (via DD Agent sidecar) | https://docs.datadoghq.com/integrations/ecs_fargate/ | métricas `ecs.fargate.*`, autodiscovery, tags do container |
| **Amazon ECS** | https://docs.datadoghq.com/integrations/amazon_ecs/ | `aws.ecs.*` métricas do cluster/serviço |
| **AWS Lambda** | https://docs.datadoghq.com/integrations/amazon_lambda/ | `aws.lambda.*`, enhanced metrics, cold start |
| **AWS RDS** | https://docs.datadoghq.com/integrations/amazon_rds/ | `aws.rds.*` |
| **AWS SQS** | https://docs.datadoghq.com/integrations/amazon_sqs/ | `aws.sqs.*` |
| **AWS ELB/ALB/NLB** | https://docs.datadoghq.com/integrations/amazon_elb/ | `aws.applicationelb.*` |
| **AWS DynamoDB** | https://docs.datadoghq.com/integrations/amazon_dynamodb/ | `aws.dynamodb.*` |
| **AWS S3** | https://docs.datadoghq.com/integrations/amazon_s3/ | `aws.s3.*` |
| **AWS CloudFront** | https://docs.datadoghq.com/integrations/amazon_cloudfront/ | `aws.cloudfront.*` |
| **AWS API Gateway** | https://docs.datadoghq.com/integrations/amazon_api_gateway/ | `aws.apigateway.*` |
| **AWS Integration setup** | https://docs.datadoghq.com/integrations/amazon_web_services/ | configuração da integração AWS, roles, métricas habilitadas |
| **Container unified metrics** | https://docs.datadoghq.com/containers/docker/data_collected/ | `container.*` métricas unificadas |

### 📊 APM, Tracing e Spans

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **APM Metrics namespace** | https://docs.datadoghq.com/tracing/metrics/metrics_namespace/ | quais métricas APM existem e como compor queries |
| **APM Runtime Metrics (geral)** | https://docs.datadoghq.com/tracing/metrics/runtime_metrics/ | `jvm.*`, `runtime.*` (varia por linguagem) |
| **Java tracer config** | https://docs.datadoghq.com/tracing/trace_collection/library_config/java/ | dd-java-agent env vars, sampling, integrações |
| **Java JVM metrics** | https://docs.datadoghq.com/tracing/metrics/runtime_metrics/java/ | métricas `jvm.*` em detalhes |
| **OpenTelemetry com Datadog** | https://docs.datadoghq.com/opentelemetry/ | OTLP ingestion, exporter, conversão de spans |
| **OTel semantic conventions → DD** | https://docs.datadoghq.com/opentelemetry/schema_semantics/ | como atributos OTel mapeiam para tags DD |
| **Trace Analytics queries** | https://docs.datadoghq.com/tracing/trace_explorer/query_syntax/ | sintaxe `@http.status:5* @duration:>1s` |
| **APM Service catalog** | https://docs.datadoghq.com/service_catalog/ | service.definition.yaml |
| **Unified Service Tagging** | https://docs.datadoghq.com/getting_started/tagging/unified_service_tagging/ | `env/service/version` setup canônico |

### 📈 Monitors

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **Monitor types — overview** | https://docs.datadoghq.com/monitors/types/ | escolher tipo certo (metric, log, trace-analytics, slo, composite...) |
| **Metric monitor** | https://docs.datadoghq.com/monitors/types/metric/ | `query alert`, `metric alert`, sintaxe |
| **Log monitor** | https://docs.datadoghq.com/monitors/types/log/ | sintaxe de log query em monitor |
| **APM/Trace Analytics monitor** | https://docs.datadoghq.com/monitors/types/apm/ | trace-analytics alert (Perfil B!) |
| **Composite monitor** | https://docs.datadoghq.com/monitors/types/composite/ | reduzir ruído combinando dois monitors |
| **Anomaly monitor** | https://docs.datadoghq.com/monitors/types/anomaly/ | algoritmos `agile/basic/robust`, parâmetros |
| **Forecast monitor** | https://docs.datadoghq.com/monitors/types/forecasts/ | previsão para alertas de capacity |
| **Outlier monitor** | https://docs.datadoghq.com/monitors/types/outlier/ | "uma task fora do padrão" |
| **Monitor configuration** | https://docs.datadoghq.com/monitors/configuration/ | `notify_no_data`, `evaluation_delay`, `renotify_interval`, todas as opções |
| **Notifications** | https://docs.datadoghq.com/monitors/notify/ | template variables (`{{value}}`, `{{is_alert}}`), integrações `@slack-`, `@pagerduty-` |
| **Notification variables** | https://docs.datadoghq.com/monitors/notify/variables/ | lista completa de variáveis para mensagem |

### 🎯 SLOs

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **SLO overview** | https://docs.datadoghq.com/service_management/service_level_objectives/ | tipos `metric` (time-slice) vs `monitor` |
| **Metric-based SLO** | https://docs.datadoghq.com/service_management/service_level_objectives/metric/ | numerator/denominator, time-slice |
| **SLO burn rate alerts** | https://docs.datadoghq.com/service_management/service_level_objectives/burn_rate/ | fórmula `14.4` (2% em 1h), `6` (10% em 6h), tabela de burn rates |
| **Error budget policy** | https://sre.google/workbook/alerting-on-slos/ | (Google SRE) janelas múltiplas, fast/slow burn |

### 📊 Dashboards

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **Dashboard JSON schema** | https://docs.datadoghq.com/api/latest/dashboards/ | estrutura completa do JSON aceito pela API |
| **Widget types** | https://docs.datadoghq.com/dashboards/widgets/ | timeseries, query_value, toplist, heatmap, etc. |
| **Template variables** | https://docs.datadoghq.com/dashboards/template_variables/ | sintaxe `$var.value`, `available_values` |
| **Functions in queries** | https://docs.datadoghq.com/dashboards/functions/ | **catálogo completo de funções** (`anomalies`, `forecast`, `derivative`, etc.) |

### 🧮 Métricas — geral

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **Metrics types** | https://docs.datadoghq.com/metrics/types/ | `COUNT`, `RATE`, `GAUGE`, `HISTOGRAM`, `DISTRIBUTION` |
| **DogStatsD** | https://docs.datadoghq.com/developers/dogstatsd/ | enviar métricas customizadas da app |
| **Distribution metrics** | https://docs.datadoghq.com/metrics/distributions/ | percentis reais agregáveis |
| **Metric tag configuration** | https://docs.datadoghq.com/metrics/custom_metrics/tag_configuration/ | configurar tags para queries percentil |
| **Custom metrics cost** | https://docs.datadoghq.com/account_management/billing/custom_metrics/ | controle de cardinalidade |

### 📜 Logs

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **Log search syntax** | https://docs.datadoghq.com/logs/explorer/search_syntax/ | construir query log para monitor |
| **Log-based metrics** | https://docs.datadoghq.com/logs/log_configuration/logs_to_metrics/ | gerar métrica a partir de log (caminho útil no Perfil B) |
| **Log to trace correlation** | https://docs.datadoghq.com/tracing/other_telemetry/connect_logs_and_traces/ | como `dd.trace_id` chega no log |
| **FireLens / Fluent Bit** | https://docs.datadoghq.com/integrations/fluentbit/ | config do log_router em ECS |

### 🔧 API & Provisionamento

| Tema | URL canônica | Quando consultar |
|------|-------------|------------------|
| **Dashboards API** | https://docs.datadoghq.com/api/latest/dashboards/ | criar/atualizar via curl |
| **Monitors API** | https://docs.datadoghq.com/api/latest/monitors/ | criar/atualizar via curl |
| **SLOs API** | https://docs.datadoghq.com/api/latest/service-level-objectives/ | idem |
| **Authentication / sites** | https://docs.datadoghq.com/api/latest/authentication/ | base URLs por site (.com/.eu/us3/us5/ap1) |
| **Terraform provider — datadog_monitor** | https://registry.terraform.io/providers/DataDog/datadog/latest/docs/resources/monitor | argumentos do recurso TF |
| **Terraform provider — datadog_dashboard_json** | https://registry.terraform.io/providers/DataDog/datadog/latest/docs/resources/dashboard_json | preservar fidelidade do JSON |
| **Terraform provider — datadog_service_level_objective** | https://registry.terraform.io/providers/DataDog/datadog/latest/docs/resources/service_level_objective | SLO via TF |

---

## Como o agente usa este índice (fluxo prático)

### Cenário: usuário pede dashboard de Fargate

1. Verificar `metrics-ecs-fargate.md` (DD Agent path) e
   `metrics-aws-fargate.md` (CloudWatch path).
2. Se a métrica desejada está → usar.
3. Se está faltando informação (ex: granularidade, tags disponíveis,
   permissão IAM necessária) → `fetch`
   https://docs.datadoghq.com/integrations/aws-fargate/ ou
   https://docs.datadoghq.com/integrations/ecs_fargate/.
4. Citar URL na resposta como "fonte: ...".

### Cenário: usuário pede monitor anomaly

1. Verificar `datadog-formulas-and-functions.md` →
   seção `anomalies()`.
2. Para configurar threshold/sensibilidade →
   `fetch` https://docs.datadoghq.com/monitors/types/anomaly/.
3. Citar parâmetros e seus efeitos com base na doc.

### Cenário: usuário pede SLO burn rate

1. Verificar `references/golden-signals.md` e
   `prompts/dd-slo.prompt.md`.
2. Para a tabela de burn rates (qual valor numérico vs % de budget em
   X horas) → `fetch`
   https://docs.datadoghq.com/service_management/service_level_objectives/burn_rate/.
3. Mostrar o cálculo: burn_rate=N corresponde a queimar X% do budget
   em Y minutos.

---

## Manutenção deste índice

- Quando uma referência local for criada/atualizada → adicionar (ou
  cruzar) com a URL canônica aqui.
- Se Datadog mudar URL (renomeação), o link ainda redireciona,
  mas atualize na próxima revisão.
- Se o agente fetch-ar uma URL que não está aqui e ela for útil em
  >2 ocasiões, **adicione**.
