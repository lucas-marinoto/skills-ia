# Datadog Observability — Project Context

> **O que é este arquivo**: a **memória do agente Datadog** deste
> repositório. O agente lê este arquivo no início de toda sessão e
> propõe atualizações conforme aprende sobre o projeto.
>
> **Como usar**: rode `/dd-bootstrap` no Copilot Chat para preencher.
> Marque pendências com `# TODO:`.
>
> **Segurança**: este arquivo NUNCA contém chaves/segredos. Só referências
> de **onde** as chaves estão armazenadas (ex: "AWS Secrets Manager:
> `datadog/api-key`"), nunca o valor.

---

## 1. Datadog Site & Acesso

- **Site**: `datadoghq.com` <!-- ou .eu, us3.datadoghq.com, us5.datadoghq.com, ap1.datadoghq.com -->
- **Organization / Sub-org**: `# TODO:`
- **Onde estão as credenciais** (apenas referência, NUNCA o valor):
  - `DD_API_KEY`: `# TODO: ex: AWS Secrets Manager arn:.../datadog/api-key`
  - `DD_APP_KEY`: `# TODO: ex: 1Password op://Engineering/Datadog/app-key`
- **Como expor no shell antes de rodar `api-import.sh`**:
  ```bash
  # TODO: exemplo concreto deste time
  ```
- **Quem tem permissão de admin no Datadog**: `# TODO:`

---

## 2. Catálogo de Serviços

| Service tag (`DD_SERVICE`) | Runtime | Framework | Repo / Path | Owner / Team | Tipo |
|---------------------------|---------|-----------|-------------|--------------|------|
| `# TODO:`                 | java-17 | spring-boot |             |              |      |

Tipos: `http-api` / `worker-async` / `batch` / `consumer` / `cron` / `frontend`.

---

## 3. Instrumentação (CRÍTICO para namespace de métrica)

### 3.1 Perfil de instrumentação

<!-- Confirmar com diagnóstico no Metrics Explorer — ver references/instrumentation-profiles.md -->

- **Perfil ativo**: `# TODO: A | B | C`
  - `A` = dd-java-agent.jar → `trace.servlet.*`, `jvm.*`, correlação completa
  - `B` = OTel-only → spans tipo `http`/`internal`, sem `jvm.*`, sem `trace.servlet.*`
  - `C` = OTel + `DD_TRACE_OTEL_ENABLED=true` → `trace.web.request.*`, sem `jvm.*`

- **Verificado em**: `# TODO: data + screenshot Metrics Explorer`

- **`trace.servlet.request.hits` aparece no Metrics Explorer?**: `# TODO: sim / não`
- **`jvm.heap_memory` aparece no Metrics Explorer?**: `# TODO: sim / não`
- **Tipo de span no trace explorer**: `# TODO: servlet | http | internal`

### 3.2 Tracer configurado

- [ ] `dd-java-agent.jar` (Datadog Java Agent)
- [ ] OpenTelemetry Java SDK → Datadog Exporter
- [ ] Ambos (`DD_TRACE_OTEL_ENABLED=true`)

**Versão / coordenada Gradle**:

```
# TODO: ex: io.opentelemetry:opentelemetry-bom:1.x
# TODO: ex: javaagent dd-java-agent.jar baixado em build, versão X
```

### 3.3 Lib interna `standalone`

- **Repo / URL**: `# TODO:`
- **Acessível via GitHub MCP?**: `# TODO: sim / não`
- **O que ela faz**: `# TODO: ex: centraliza config OTel, adiciona spans X, injeta tags Y`
- **Tags que injeta automaticamente em todos os spans/métricas**:
  - `# TODO:`
- **Métricas customizadas que ela emite** (via dogstatsd ou OTel):
  - `# TODO:`
- **Como é importada no `build.gradle`**:
  ```
  # TODO: ex: implementation("com.empresa.observability:standalone:1.x")
  ```

### 3.3 Apdex

- **Apdex T (threshold de satisfação) por serviço**: `# TODO: default Datadog 500ms`

### 3.4 Métricas customizadas conhecidas (emitidas pela app)

| Métrica                          | Origem                | Unidade | O que mede |
|----------------------------------|-----------------------|---------|------------|
| `# TODO: ex: app.post.published` | dogstatsd / Micrometer | count   | posts publicados com sucesso |

---

## 4. Ambientes

| `env:` tag | Descrição | Cluster ECS | URL/Host |
|------------|-----------|-------------|----------|
| `prod`     |           |             |          |
| `stg`      |           |             |          |
| `dev`      |           |             |          |

Canários ou cells? `# TODO:`

Como a tag `version:` é definida: `# TODO: git sha curto | semver | timestamp build`

---

## 5. Estratégia de Tags

Tags **obrigatórias** em toda métrica/log/trace:

- `env`
- `service`
- `version`
- `team`
- `# TODO: outras (region, cost-center, customer, tier...)`

Como chegam até o Datadog:

- Container da app: env vars `DD_ENV`, `DD_SERVICE`, `DD_VERSION` na
  task definition (substituídas pelo pipeline via properties).
- Sidecar DD Agent: `DD_TAGS` na task definition.
- FireLens: `dd_service` / `dd_source` no log_router config.

---

## 6. Plataforma de Deploy (ECS Fargate + AWS CLI)

### 6.1 Estrutura

- Pasta com task definitions: `# TODO: ecs/` ou `# TODO: infra/ecs/`
- Template de task definition: `# TODO: caminho`
- Arquivo de properties (substituído pelo pipeline): `# TODO:`
- Script de deploy: `# TODO: ecs/deploy.sh ou .github/workflows/deploy.yml`

### 6.2 Containers no task definition (já configurado pelo time — não mexer)

| Container | Imagem | Função | Env vars `DD_*` setadas |
|-----------|--------|--------|-------------------------|
| App       | `# TODO:` | aplicação principal | `DD_ENV`, `DD_SERVICE`, `DD_VERSION`, `DD_LOGS_INJECTION`, ... |
| DD Agent  | `public.ecr.aws/datadog/agent:7` | sidecar de traces/métricas | `DD_API_KEY` (de secret), `DD_SITE`, `DD_APM_ENABLED`, ... |
| FireLens  | `# TODO: amazon/aws-for-fluent-bit` | log routing | (config via Fluent Bit) |

### 6.3 Confirmações relevantes para a observabilidade

- [ ] `DD_API_KEY` no sidecar vem de **AWS Secrets Manager** (não inline)
- [ ] `DD_LOGS_INJECTION=true` no container da app (correlação log↔trace)
- [ ] FireLens enviando logs para `service:$DD_SERVICE`
- [ ] APM habilitado: `DD_APM_ENABLED=true`, `DD_APM_NON_LOCAL_TRAFFIC=true`
- [ ] dogstatsd exposto (se a app emite métricas customizadas):
  `DD_DOGSTATSD_NON_LOCAL_TRAFFIC=true`

---

## 7. Infraestrutura de Dados

| Tipo  | Engine                | Identificador (ARN/nome) | Tag para correlação |
|-------|-----------------------|--------------------------|---------------------|
| RDB   | `# TODO: ex: RDS PG`  |                          |                     |
| NoSQL | `# TODO: ex: DynamoDB`|                          |                     |
| Cache | `# TODO: ex: Redis`   |                          |                     |
| Queue | `# TODO: ex: SQS`     |                          |                     |
| Stream| `# TODO: ex: Kafka`   |                          |                     |

---

## 8. Endpoints / Rotas detectados

Lista de rotas (vira `resource_name` no APM). Útil para focar monitors.

| Método | Rota                | Handler / Controller | Criticidade |
|--------|---------------------|----------------------|-------------|
| `# TODO:` |                  |                      | crítico / normal / baixa |

---

## 9. Dependências Externas

APIs / serviços de terceiros chamados, com impacto se caírem.

| Dependência | Domínio | Cliente Java     | `peer.service` | Impacto se cair | Retry/CB? |
|-------------|---------|------------------|----------------|-----------------|-----------|
| `# TODO:`   |         | WebClient/Feign  |                | hard / degraded / async |       |

---

## 10. SLOs declarados

| SLI                 | Service | Target | Janela | SLO ID Datadog |
|---------------------|---------|--------|--------|----------------|
| availability        | `# TODO:` | 99.9% | 30d    |                |
| latency p99 < 1s    |         |        |        |                |
| freshness lag < 30s |         |        |        |                |

Política de error budget: `# TODO: o que acontece quando queima >50% do budget?`

---

## 11. Canais de Notificação

> Sempre confirmar com o usuário antes de usar. Ver §11 em bootstrap
> se ainda vazio. O agente nunca assume um canal — pergunta ou confirma.

| Severidade | Handle Datadog               | Tipo                | Quando usar                                  |
|------------|------------------------------|---------------------|----------------------------------------------|
| P1 (page)  | `# TODO: @pagerduty-<x>`     | PagerDuty / Opsgenie| impacto direto em usuário em prod, paging     |
| P2 (alert) | `# TODO: @slack-<canal>`     | Slack / Teams       | degradação sem queda, horário comercial       |
| P3 (info)  | `# TODO: @<email ou slack>`  | Email / Slack baixo | tendências, capacity, informativo             |
| Ticket     | `# TODO: @webhook-snow-<x>`  | ServiceNow / Jira   | incidentes que viram ticket automaticamente   |

**Integração configurada no Datadog?**: `# TODO: sim / não (se não, orientar antes de criar monitors)`

**URL base de Runbooks**: `# TODO: ex: https://wiki.empresa.com/runbooks/`

---

## 12. Decisões Arquiteturais

- **Provisionamento Datadog padrão deste time**: `# TODO: JSON via API (default) | Terraform | misto`
- **Onde os JSONs ficam**: `# TODO: infra/datadog/{dashboards,monitors,slos}/`
- **Quem aplica**: `# TODO: dev individual via api-import.sh | GitHub Action no merge para main`
- **Drift detection**: `# TODO: sim, via tf plan agendado | não`

---

## 13. Glossário de Domínio

Termos específicos do produto que aparecem em métricas customizadas,
dashboards e monitors:

- **`# TODO:`**: definição

---

## 14. Recursos Datadog ativos (atualizar a cada deploy)

| Tipo       | Nome                                                    | ID            |
|------------|---------------------------------------------------------|---------------|
| Dashboard  | `# TODO: ex: api — Service Overview (SRE)`              | `xxx-yyy-zzz` |
| Monitor    | `# TODO:`                                               |               |
| SLO        | `# TODO:`                                               |               |

---

## 15. Histórico de incidentes que motivaram monitors

Padrões já vistos que motivaram alertas específicos:

- `# TODO: ex: 2026-03 — pico de p99 por DB connection pool esgotado → monitor de pool > 80%`
