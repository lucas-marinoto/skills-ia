# Java 17 + ECS Fargate: GitHub Actions e Terraform

Referência de uma aplicação Java 17/Gradle implantada em múltiplas contas AWS usando:

- GitFlow: `feature/* -> develop -> release -> main`.
- GitHub Actions com workflows reutilizáveis e encadeados.
- Autenticação AWS por OIDC, sem access keys permanentes.
- Imagens Docker no Amazon ECR com tag semântica e Git SHA.
- Terraform com estado separado por ambiente.
- Amazon ECS Fargate, ALB/Target Group, CloudWatch, Datadog Agent e FireLens.
- Rollback automático do ECS e rollback manual declarativo.

> A pasta `shared-workflows-repo/` representa o repositório central de workflows. Para que este laboratório execute dentro de um único repositório, cópias equivalentes também ficam em `.github/workflows/`.

## Estrutura

```text
.
├── .config_popes.yaml
├── .github/
│   ├── dependabot.yml
│   └── workflows/
│       ├── pipeline.yml
│       ├── rollback.yml
│       ├── reusable-ci.yml
│       ├── reusable-release.yml
│       └── reusable-deploy.yml
├── app/
│   ├── Dockerfile
│   ├── build.gradle.kts
│   ├── settings.gradle.kts
│   └── src/
├── infra/
│   ├── bootstrap/platform/
│   ├── modules/ecs-service/
│   ├── environments/
│   └── *.tf
├── scripts/
│   └── publish-image.sh
└── shared-workflows-repo/
    └── .github/workflows/
```

## Fluxo de entrega

| Evento | Resultado |
|---|---|
| PR para `develop`, `release` ou `main` | Compila, testa, valida configuração e constrói a imagem sem publicar |
| Push em `develop` | Gera prerelease `dev`, publica imagem e implanta em DEV |
| Push em `release` | Gera prerelease `rc`, publica imagem e implanta em HML |
| Push em `main` | Gera release estável, publica imagem e implanta em PROD |
| `workflow_dispatch` em `rollback.yml` | Reimplanta uma tag imutável conhecida no ambiente escolhido |

A imagem implantada usa o formato:

```text
v<semantic-version>-<git-sha-curto>
```

Exemplos: `v1.4.0-dev.2-a1b2c3d`, `v1.4.0-rc.1-a1b2c3d`, `v1.4.0-a1b2c3d`.

## Configuração inicial

1. Edite `.config_popes.yaml` e substitua contas, roles OIDC, bucket de state e o ARN do segredo Datadog de cada conta.
2. Crie no GitHub os environments `dev`, `hml` e `prod`. Configure aprovação obrigatória ao menos em `hml` e `prod`.
3. Configure as trust policies OIDC para aceitar apenas este repositório e o environment correto, por exemplo `repo:OWNER/REPO:environment:prod`.
4. O bootstrap cria um bucket S3 versionado por ambiente; o backend usa lockfile nativo do S3.
5. Aplique `infra/bootstrap/platform` uma vez em cada conta antes do primeiro release. O ECR é separado do stack da aplicação porque a imagem precisa existir antes do primeiro `terraform apply` do serviço.
6. Garanta que a role de publicação só possa enviar imagens ao ECR e que a role de deploy tenha somente as permissões necessárias ao Terraform.
7. Use Conventional Commits (`feat:`, `fix:`, `perf:`, `BREAKING CHANGE:`) para que o semantic-release determine a versão.

O arquivo `.config_popes.yaml` contém somente identificadores e parâmetros não secretos. Cada ambiente referencia um segredo no AWS Secrets Manager da própria conta; o valor da API key nunca entra no GitHub.

### Bootstrap da plataforma por conta

Execute com credenciais administrativas controladas, uma vez por conta:

```bash
cd infra/bootstrap/platform
terraform init
terraform apply \
  -var='repository_name=hello-ecs' \
  -var='terraform_state_bucket=replace-me-terraform-state-dev' \
  -var='aws_region=us-east-1'
```

Em uma plataforma real, mantenha esse bootstrap em um repositório de fundação e com backend remoto próprio. A pipeline falha explicitamente antes do build caso o repositório não exista.

## Workflows centrais em outro repositório

No cenário real, mova os três arquivos `reusable-*.yml` para um repositório como `OWNER/platform-workflows` e altere o caller:

```yaml
jobs:
  ci:
    uses: OWNER/platform-workflows/.github/workflows/reusable-ci.yml@<commit-sha>
```

Use um SHA completo ou uma tag protegida para evitar que uma alteração inesperada no repositório central afete todos os consumidores. O GitHub não aceita workflows reutilizáveis em subpastas de `.github/workflows`.

## Estratégia de rollback

1. **Automático por inicialização/health check:** ECS deployment circuit breaker com rollback.
2. **Automático por métrica:** alarmes de targets unhealthy e HTTP 5xx vinculados ao deployment.
3. **Manual e auditável:** `rollback.yml` recebe uma tag imutável anterior e executa `terraform plan/apply`.
4. **Estado consistente:** não usamos `aws ecs update-service` como mecanismo padrão de rollback, pois isso geraria drift em relação ao Terraform.

Para produção de alta criticidade, evolua o serviço de rolling update para canary/blue-green, com dois target groups e promoção explícita.

## Comandos locais

```bash
cd app
gradle clean test build

docker build -t hello-ecs:local .
docker run --rm -p 8080:8080 hello-ecs:local
curl http://localhost:8080/health
```

```bash
cd infra
terraform fmt -recursive
terraform init -backend=false
terraform validate
```

## Decisões de segurança

- OIDC e tokens temporários, sem secrets de access key.
- `GITHUB_TOKEN` com permissões mínimas por job.
- ECR com uma única tag imutável por artefato e scan-on-push.
- Push idempotente: um rerun reutiliza a mesma imagem `versão+SHA`, sem sobrescrever tags.
- Verificação da conta AWS após assumir a role, reduzindo risco de deploy cross-account incorreto.
- Aplicação em subnets privadas, sem IP público.
- Porta do FireLens `24224` não é exposta no security group.
- Segredo Datadog lido do Secrets Manager pela task execution role.
- Concorrência serializada por ambiente.
- State remoto em S3 com versionamento e lockfile nativo; um state separado por ambiente.
- Plan salvo e aplicado no mesmo job.
- Imagem verificada no ECR antes do Terraform.
- Dependabot para GitHub Actions e Gradle.

Considere fixar todas as actions em SHAs completos na implantação corporativa e atualizar esses SHAs por PR automatizado. Também substitua o listener HTTP por HTTPS/ACM, limite `allowed_ingress_cidrs` e avalie endpoints privados para ECR, S3, CloudWatch, Secrets Manager e SSM.
