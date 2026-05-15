---
mode: 'agent'
description: 'Bootstrap inicial da memória Datadog. Descobre serviços, instrumentação (OTel/DD agent), Gradle/Java, ECS task definition, properties de pipeline e dependências externas. Popula docs/observability/memory/CONTEXT.md.'
tools: ['codebase', 'search', 'editFiles', 'githubRepo', 'usages', 'fetch']
---

# /dd-bootstrap — Discovery do contexto da aplicação

Você está iniciando ou atualizando a memória Datadog deste projeto.

## Etapa 1 — Inspecionar o repositório

**Antes de perguntar qualquer coisa**, varra o repo e levante o que
conseguir sozinho. Reporte em 8-12 bullets o que **descobriu** vs o que
ficou **ambíguo**.

### 1.1 Stack de build / runtime (foco JVM/Gradle)

- `build.gradle` / `build.gradle.kts` / `settings.gradle*` →
  - Linguagem (Java/Kotlin/Groovy) e versão (`java { toolchain { ... }}`)
  - Plugins relevantes: `org.springframework.boot`, `io.quarkus`,
    `io.micronaut.application`, `org.openapi.generator`, `jacoco`
  - Dependências que sinalizam framework:
    - `spring-boot-starter-web`, `spring-webmvc`, `spring-webflux`
    - `quarkus-resteasy*`, `io.quarkus:quarkus-vertx-http`
    - `micronaut-http-server-netty`
    - `io.ktor:ktor-server-*`
    - `io.vertx:vertx-web`
- `gradle.properties`, `gradle/wrapper/gradle-wrapper.properties` →
  versão do Gradle.
- `Dockerfile`, `docker-compose*.yml` → como a app é empacotada
  (`-javaagent:` no `ENTRYPOINT`?).
- Multi-módulo? (`include` no `settings.gradle`)

### 1.2 Instrumentação (CRÍTICO — define namespace das métricas)

Procure indícios de qual tracer está rodando:

- **DD Java agent**:
  - `dd-java-agent.jar` em `Dockerfile`, `ENTRYPOINT`, scripts de start.
  - `com.datadoghq:dd-java-agent` no Gradle (raro — geralmente é
    baixado em build time).
  - Env vars `DD_TRACE_*` na task definition.
- **OpenTelemetry**:
  - Dependências `io.opentelemetry:opentelemetry-api`,
    `opentelemetry-sdk`, `opentelemetry-instrumentation-*`.
  - `opentelemetry-javaagent.jar` em scripts de start.
  - Env vars `OTEL_*` (`OTEL_SERVICE_NAME`,
    `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_TRACES_EXPORTER`).
  - **OTel Collector** rodando como sidecar (vs export direto).
- **Lib "standalone"** (instrumentação interna do time):
  - Procure `implementation` ou `api` em `build.gradle` com nome
    contendo `standalone`, `observability`, `tracing`, ou prefixo da
    organização.
  - Reporte exatamente qual coordenada Gradle aparece.
- **Logging para Datadog**:
  - Logback/Log4j2 com `MDC` carregando `dd.trace_id`, `dd.span_id`
    → log injection ativo.
  - Configuração FireLens (vide 1.3).
- **dogstatsd customizado**:
  - `com.datadoghq:java-dogstatsd-client`,
    `io.micrometer:micrometer-registry-statsd` →
    métricas customizadas via UDP.

Reporte qual cenário se encaixa: `dd-agent-only`,
`otel-only`, `otel+dd-agent`, ou `nenhum-detectado`.

### 1.3 Plataforma de deploy

Procure especificamente:

- Diretório `ecs/` ou `infra/ecs/` →
  - Template de task definition (`task-definition.json` ou
    `*.template.json`).
  - Arquivo de **properties** (`*.properties`, `*.env`, `*.yaml`) que o
    pipeline usa para substituição (variáveis tipo `${SERVICE_NAME}`,
    `${DD_ENV}` no template).
  - Scripts de deploy (`deploy.sh`, `register-task.sh`).
- No template de task definition, identifique e reporte:
  - **Container da aplicação** — qual a imagem, `entryPoint`,
    `command`, env vars `DD_*` setadas.
  - **Sidecar Datadog Agent** — geralmente
    `public.ecr.aws/datadog/agent:*` ou
    `datadog/agent:*`. Confirme se tem `DD_API_KEY` vindo de
    secret AWS (não inline).
  - **Container FireLens** — `amazon/aws-for-fluent-bit` ou imagem
    custom. Confirme `logConfiguration.logDriver: awsfirelens` no
    container principal.
- `serverless.yml`, `Dockerfile`, `helm/` → outras pistas.

### 1.4 Endpoints e dependências externas (vir do código)

Mapeie endpoints e dependências para saber o que monitorar:

- **Endpoints HTTP**: anotações Spring
  (`@RestController`, `@RequestMapping`, `@GetMapping`,
  `@PostMapping`), JAX-RS (`@Path`, `@GET`, `@POST`),
  Micronaut (`@Controller`, `@Get`, `@Post`). Liste rotas
  identificadas (até ~15) — vira `resource_name` nos monitors.
- **Clientes externos**:
  - `RestTemplate`, `WebClient`, `Feign`, `OkHttpClient`,
    `HttpClient` → chamadas HTTP outbound (qual host?).
  - `JdbcTemplate`, `EntityManager`, drivers JDBC
    (`postgresql`, `mysql-connector`, `mariadb`) → DB SQL.
  - `MongoClient`, `RedisTemplate`/`Lettuce`/`Jedis`,
    `ElasticsearchClient` → NoSQL/cache/search.
  - `AmazonSQSClient`/`SqsClient`, `KafkaTemplate`, `RabbitTemplate`
    → mensageria.
  - **APIs de domínio**: tudo que parece chamar um terceiro
    (`facebook`, `instagram`, `meta`, `linkedin`, `twitter`/`x`,
    `tiktok` etc, se for SaaS de social media). Reporte cada
    host/domínio identificado.

### 1.5 Métricas customizadas

- Procure por `StatsDClient`, `Metrics.counter(...)`,
  `MeterRegistry.counter(...)`, `@Timed`, `@Counted` →
  liste métricas que a app emite (são as métricas customizadas que vão
  aparecer no Datadog).

### 1.6 CI/CD e segredos

- `.github/workflows/*.yml`, `buildspec.yml`, `.gitlab-ci.yml`,
  `azure-pipelines.yml` → como deploya.
- Procure menções a `DD_API_KEY`, `DD_APP_KEY` → onde estão
  armazenadas (secret manager, GH secret, Vault). Se aparecem
  hardcoded em qualquer lugar versionado → **flag de segurança
  imediato**, reporte antes de continuar.

## Etapa 2 — Perguntar somente o que falta

Use perguntas em lotes pequenos (3-4 por rodada). Cubra em ordem:

### Lote 1 — Datadog & segurança de credenciais

1. **Site Datadog**: `datadoghq.com` (US1) | `datadoghq.eu` |
   `us3.datadoghq.com` | `us5.datadoghq.com` | `ap1.datadoghq.com`?
2. **Onde estão `DD_API_KEY` e `DD_APP_KEY`** hoje? (AWS Secrets
   Manager / GH Secrets / 1Password / Vault / não sei)
3. **Confirme que NÃO estão em arquivo versionado.** Se estão, esta
   é a primeira coisa a corrigir — pare e oriente rotação +
   `.gitignore` antes de continuar.

### Lote 2 — Instrumentação e diagnóstico de perfil

Pergunte **só** o que não conseguiu inferir na etapa 1.2. Esta parte
é crítica — define que métricas existem e quais queries usar.

4. **Tracer / perfil de instrumentação**:
   Explique os 3 perfis em uma frase cada e pergunte qual se encaixa:

   - **Perfil A** (dd-java-agent): `-javaagent:dd-java-agent.jar` no
     container → `trace.servlet.*`, `jvm.*`, correlação
     infra↔trace, logs com `dd.trace_id` injetado.
   - **Perfil B** (OTel-only): OTel SDK → DD Exporter → Datadog.
     Spans aparecem como `type:http`/`internal`. Sem `jvm.*`, sem
     `trace.servlet.*`, sem correlação automática.
   - **Perfil C** (OTel + DD Agent com `DD_TRACE_OTEL_ENABLED=true`):
     DD Agent processa spans OTLP e gera `trace.web.request.*`.
     Sem JVM. Correlação de infra parcial.

   Se o usuário não souber, ofereça o diagnóstico rápido:
   > "Abra o Datadog → Metrics Explorer → busque
   > `trace.servlet.request.hits` com `service:<seu-serviço>`.
   > Tem dado? Se sim → Perfil A ou C. Se não → Perfil B.
   > E `jvm.heap_memory`? Tem dado? Se sim → Perfil A puro."

5. **Task definition template**: peça o arquivo ou trecho:
   > "Pode me passar o template de task definition que o pipeline
   > usa com `sed`? Quero confirmar as env vars `DD_*` do sidecar
   > e do container da app (especialmente `DD_TRACE_OTEL_ENABLED`,
   > `DD_LOGS_INJECTION`, `DD_DOGSTATSD_NON_LOCAL_TRAFFIC`)."
   
   Se preferir não colar o arquivo inteiro, peça ao menos o output de:
   ```bash
   grep -i "DD_\|datadog\|otel\|firelens" ecs/task-definition*.json
   ```

6. **Lib `standalone`**: qual o repo/URL? Posso consultar via MCP do
   GitHub? O que ela faz — só centraliza a config OTel ou adiciona
   spans/métricas customizadas? Que tags ela injeta? Ela configura
   `DD_TRACE_OTEL_ENABLED`?
7. **Apdex T**: configurado por serviço? Default Datadog é 500ms.

### Lote 3 — Catálogo de serviços e ambientes

7. **Serviços neste repo**: nome no APM (`DD_SERVICE`), runtime,
   owner/team, tipo (`http-api`, `worker`, `consumer`, `batch`,
   `cron`). Se é monorepo, liste todos.
8. **Ambientes**: nomes exatos das tags `env:` (`prod`, `stg`, `dev`,
   `qa`, ...). Há canários ou cells?
9. **Versão**: tag `version:` é git sha curto, semver, timestamp?

### Lote 4 — Infraestrutura e tags

10. **Cluster ECS**: nome do(s) cluster(s) por ambiente.
11. **Dados** confirmados (do que você detectou na 1.4): RDS,
    DynamoDB, Mongo Atlas, Redis (ElastiCache/Upstash?), filas SQS,
    streams Kafka/Kinesis. Quais nomes/ARNs estão em prod?
12. **Tags obrigatórias extras**: além de `env/service/version/team`,
    o time exige outras? (ex: `region`, `cost-center`,
    `customer`, `tier`).

### Lote 5 — Dependências externas

13. **APIs de redes sociais / terceiros**: quais hosts (do que você
    detectou em 1.4), qual a tag `peer.service` usada para cada,
    qual o impacto se cair (hard fail / degraded / async retry)?
14. **Há retry/circuit-breaker**? (Resilience4j, Spring Retry?) →
    afeta como interpretar métrica de erro.

### Lote 6 — SLOs, alertas e canais de notificação

15. **SLOs já declarados**? Para cada: SLI, target, janela, status
    atual.

16. **Canais de notificação** — pergunta crítica, sempre explícita:
    > "Como o time quer ser notificado quando um monitor disparar?
    > Preciso saber o canal por severidade. As opções mais comuns:
    >
    > - **P1** (paging, acorda alguém): PagerDuty, Opsgenie, SMS?
    >   Ex: `@pagerduty-<service>`, `@opsgenie-<team>`
    > - **P2** (alerta, resposta em horário comercial): Slack, Teams?
    >   Ex: `@slack-<nome-do-canal>`, `@webhook-teams-eng`
    > - **P3** (informativo, pode ser email): email do time?
    >   Ex: `@eng-team@empresa.com`
    > - **ServiceNow / ticketing**: webhook configurado?
    >   Ex: `@webhook-servicenow-critical`
    >
    > Se ainda não há integração configurada no Datadog, diga —
    > oriento como configurar antes de criar os monitors."

17. **Runbooks**: onde ficam? (wiki interna, Confluence, Notion, repo
    de docs, README do serviço). URL base para compor o link no
    `message` dos monitors.
18. **Padrão de provisionamento Datadog**: JSON+API (default desta
    skill), Terraform (registrar como time já tem TF) ou misto?

## Etapa 3 — Gravar a memória

Preencha `docs/observability/memory/CONTEXT.md` a partir de
`docs/observability/memory/CONTEXT.template.md`. **Mostre o diff**
antes de salvar (via Edit, não Write silencioso).

Use `# TODO:` em campos onde o usuário não soube responder — deixe
explícito que ficou em aberto, não invente.

## Etapa 4 — Consultar standalone via GitHub MCP (opcional)

Se o usuário deu o URL/repo da lib `standalone` e ela está acessível
via GitHub MCP **dentro do escopo permitido**, ofereça:

> Quer que eu consulte o repo `standalone` agora para mapear o que ela
> emite (spans nomeados, métricas customizadas, tags injetadas)? Isso
> me ajuda a usar nomes reais nos monitors em vez dos defaults
> genéricos do OTel/DD agent.

Atenção: ferramentas `mcp__github__*` deste ambiente são restritas a
repositórios autorizados. Se o repo da `standalone` está fora desse
escopo, **registre o URL em `CONTEXT.md` para consulta humana** e
prossiga com defaults.

## Etapa 5 — Resumo

Termine com:

- Resumo em 5 linhas do que ficou registrado.
- Lista de `# TODO:` pendentes.
- **Alertas de segurança** se algum: chave hardcoded, `.env`
  versionado, etc.
- Próximo passo recomendado: `/dd-dashboard` para o serviço principal,
  ou `/dd-monitor` se já tem prioridade clara.
