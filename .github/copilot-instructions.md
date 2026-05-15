# GitHub Copilot — Instruções do Workspace

Este repositório usa a skill **Datadog SRE / Observability** para padronizar
métricas, dashboards, monitors, SLOs e provisionamento (JSON via API ou
Terraform).

## Como engajar a skill

- **Chat mode**: selecione `Datadog SRE` no seletor de chat modes do Copilot
  Chat para entrar no agente especializado.
- **Prompts**: digite `/` no Copilot Chat para listar os prompts
  disponíveis (`/dd-bootstrap`, `/dd-dashboard`, `/dd-monitor`, `/dd-slo`,
  `/dd-deploy`).
- **Memória do projeto**: o agente lê e mantém atualizado
  `docs/observability/memory/CONTEXT.md` — esse arquivo guarda serviços,
  tags, SLOs, dependências e canais de alerta. É a fonte da verdade.

## Convenções de saída

Quando o agente Datadog gerar artefatos:

- Dashboards e monitors devem ser entregues em **JSON puro do Datadog** e,
  quando solicitado, no **Terraform equivalente** (`datadog_dashboard_json`
  ou `datadog_monitor`).
- O agente **sempre pergunta antes** qual formato o usuário quer (JSON,
  Terraform ou ambos) e qual o método de deploy (import via UI, `curl` para
  API ou `terraform apply`).
- Toda query Datadog deve respeitar a estratégia de tags definida em
  `docs/observability/memory/CONTEXT.md` (ex: `env`, `service`, `version`,
  `team`).

## Princípios

- Toda métrica e monitor proposto deve estar mapeado a **Golden Signals**
  (latência, tráfego, erros, saturação) ou **RED/USE**.
- Thresholds não são inventados: vêm do SLO/erro budget definido em
  `CONTEXT.md`, ou o agente pergunta antes de assumir valores.
- Antes de criar dashboards/monitors, o agente confirma o **contexto da
  aplicação** (serviço, ambiente, dependências) se ainda não estiver na
  memória.

## Referências internas

- Catálogo de métricas: `docs/observability/references/`
- Templates (JSON e Terraform): `docs/observability/templates/`
- Guia completo de uso: `docs/observability/README.md`
