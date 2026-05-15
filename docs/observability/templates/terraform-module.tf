###############################################################################
# Módulo Datadog — esqueleto Terraform
#
# Use junto com:
#  - dashboard.template.json (consumido via datadog_dashboard_json)
#  - monitor.template.json   (referência de estrutura)
###############################################################################

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    datadog = {
      source  = "DataDog/datadog"
      version = "~> 3.0"
    }
  }
}

provider "datadog" {
  api_key = var.dd_api_key
  app_key = var.dd_app_key
  api_url = "https://api.${var.dd_site}/"
}

###############################################################################
# Variáveis
###############################################################################

variable "dd_api_key" {
  type      = string
  sensitive = true
}

variable "dd_app_key" {
  type      = string
  sensitive = true
}

variable "dd_site" {
  type        = string
  default     = "datadoghq.com"
  description = "datadoghq.com | datadoghq.eu | us3.datadoghq.com | us5.datadoghq.com | ap1.datadoghq.com"
}

variable "service" {
  type        = string
  description = "Tag service: do unified service tagging"
}

variable "env" {
  type        = string
  description = "prod | stg | dev"
}

variable "team" {
  type        = string
  description = "Owner team (vira tag team:)"
}

variable "framework" {
  type        = string
  description = "Namespace APM Datadog. Java/Spring → 'servlet' (visão de borda) ou 'spring.handler' (após routing). Outros: 'netty' (reactive), 'quarkus', 'micronaut'. Ver references/metrics-java-jvm.md"
  default     = "servlet"
}

variable "client_namespace" {
  type        = string
  description = "Namespace de client HTTP outbound. Spring → 'spring.web.client'. OkHttp/Apache → 'http.client'."
  default     = "spring.web.client"
}

variable "notification_critical" {
  type        = string
  description = "Ex: @pagerduty-prod @slack-eng-alerts"
}

variable "notification_warning" {
  type        = string
  description = "Ex: @slack-eng-alerts"
}

variable "slo_availability_target" {
  type        = number
  default     = 99.9
  description = "Target SLO em %"
}

variable "slo_latency_p99_ms" {
  type        = number
  default     = 1000
  description = "Target p99 latency em ms"
}

###############################################################################
# Locals
###############################################################################

locals {
  base_tags = [
    "env:${var.env}",
    "service:${var.service}",
    "team:${var.team}",
    "managed-by:terraform"
  ]
}

###############################################################################
# Dashboard — usa o JSON 1:1 (preserva fidelidade total com o template)
###############################################################################

resource "datadog_dashboard_json" "service_overview" {
  dashboard = templatefile("${path.module}/dashboards/${var.service}-overview.json", {
    SERVICE   = var.service
    ENV       = var.env
    FRAMEWORK = var.framework
  })
}

###############################################################################
# Monitor — Error rate (Golden: Errors)
###############################################################################

resource "datadog_monitor" "error_rate" {
  name = "[P1][${var.env}][${var.service}] Error rate > 1% (Golden: Errors)"
  type = "query alert"

  message = templatefile("${path.module}/messages/error_rate.tftpl", {
    service   = var.service
    env       = var.env
    team      = var.team
    notify    = var.notification_critical
    dashboard = datadog_dashboard_json.service_overview.url
  })

  query = <<-EOT
    sum(last_10m):(
      sum:trace.${var.framework}.request.errors{env:${var.env},service:${var.service}}.as_count()
      /
      sum:trace.${var.framework}.request.hits{env:${var.env},service:${var.service}}.as_count()
    ) * 100 > 1
  EOT

  monitor_thresholds {
    critical = 1
    warning  = 0.5
  }

  notify_no_data      = true
  no_data_timeframe   = 20
  renotify_interval   = 60
  evaluation_delay    = 60
  new_host_delay      = 300
  require_full_window = false
  notify_audit        = true
  include_tags        = true

  tags = concat(local.base_tags, ["severity:p1", "signal:golden-errors"])
}

###############################################################################
# Monitor — Latency p99 (Golden: Latency)
###############################################################################

resource "datadog_monitor" "latency_p99" {
  name = "[P2][${var.env}][${var.service}] p99 latency > ${var.slo_latency_p99_ms}ms (Golden: Latency)"
  type = "query alert"

  message = "## Sintoma\np99 acima do SLO.\n\n## Donos\n@${var.team}\n\n${var.notification_warning}"

  query = <<-EOT
    avg(last_5m):p99:trace.${var.framework}.request.duration{env:${var.env},service:${var.service}} > ${var.slo_latency_p99_ms / 1000}
  EOT

  monitor_thresholds {
    critical = var.slo_latency_p99_ms / 1000
    warning  = (var.slo_latency_p99_ms * 0.7) / 1000
  }

  evaluation_delay    = 60
  renotify_interval   = 240
  require_full_window = false

  tags = concat(local.base_tags, ["severity:p2", "signal:golden-latency"])
}

###############################################################################
# Monitor — Fargate CPU (USE: Utilization)
###############################################################################

resource "datadog_monitor" "fargate_cpu" {
  name = "[P2][${var.env}][${var.service}] CPU > 80% por 10m (USE: Utilization)"
  type = "query alert"

  message = "Saturação iminente. @${var.team} ${var.notification_warning}"

  query = <<-EOT
    avg(last_10m):
      avg:container.cpu.usage{env:${var.env},service:${var.service}}
      / avg:container.cpu.limit{env:${var.env},service:${var.service}}
      * 100 > 80
  EOT

  monitor_thresholds {
    critical = 80
    warning  = 70
  }

  evaluation_delay    = 60
  new_host_delay      = 300
  require_full_window = false

  tags = concat(local.base_tags, ["severity:p2", "signal:use-utilization"])
}

###############################################################################
# Monitor — JVM Heap (USE: Utilization) — Java apps com dd-java-agent
###############################################################################

resource "datadog_monitor" "jvm_heap" {
  name = "[P2][${var.env}][${var.service}] JVM heap > 85% por 10m (USE: Utilization)"
  type = "query alert"

  message = "Pressão de GC iminente. Considere aumentar heap ou investigar leak. @${var.team} ${var.notification_warning}"

  query = <<-EOT
    avg(last_10m):
      avg:jvm.heap_memory{env:${var.env},service:${var.service}}
      / avg:jvm.heap_memory_max{env:${var.env},service:${var.service}}
      * 100 > 85
  EOT

  monitor_thresholds {
    critical = 85
    warning  = 75
  }

  evaluation_delay    = 60
  new_host_delay      = 300
  require_full_window = false

  tags = concat(local.base_tags, ["severity:p2", "signal:use-utilization", "resource:jvm-heap"])
}

###############################################################################
# SLO — Availability 30d
###############################################################################

resource "datadog_service_level_objective" "availability" {
  name        = "[${var.env}][${var.service}] Availability ${var.slo_availability_target}% (30d)"
  type        = "metric"
  description = "SLI: requests com http.status_code não-5xx / total. Budget: ${100 - var.slo_availability_target}% = ${format("%.1f", (100 - var.slo_availability_target) * 30 * 24 * 60 / 100)} min em 30d."

  query {
    numerator   = "sum:trace.${var.framework}.request.hits{env:${var.env},service:${var.service},!http.status_code:5*}.as_count()"
    denominator = "sum:trace.${var.framework}.request.hits{env:${var.env},service:${var.service}}.as_count()"
  }

  thresholds {
    timeframe = "30d"
    target    = var.slo_availability_target
    warning   = var.slo_availability_target + (100 - var.slo_availability_target) * 0.5
  }

  tags = concat(local.base_tags, ["signal:slo"])
}

###############################################################################
# Burn rate alerts (2 janelas — fast & slow)
###############################################################################

resource "datadog_monitor" "slo_fast_burn" {
  name = "[P1][${var.env}][${var.service}] SLO fast burn — 2% budget em 1h"
  type = "slo alert"

  message = "Queimando budget rápido demais. @${var.team} ${var.notification_critical}"

  query = "burn_rate(\"${datadog_service_level_objective.availability.id}\").over(\"1h\").long_window(\"5m\") > 14.4"

  tags = concat(local.base_tags, ["severity:p1", "signal:slo-burn-rate"])
}

resource "datadog_monitor" "slo_slow_burn" {
  name = "[P2][${var.env}][${var.service}] SLO slow burn — 10% budget em 6h"
  type = "slo alert"

  message = "Queima sustentada. @${var.team} ${var.notification_warning}"

  query = "burn_rate(\"${datadog_service_level_objective.availability.id}\").over(\"6h\").long_window(\"30m\") > 6"

  tags = concat(local.base_tags, ["severity:p2", "signal:slo-burn-rate"])
}

###############################################################################
# Outputs
###############################################################################

output "dashboard_url" {
  value = datadog_dashboard_json.service_overview.url
}

output "monitor_ids" {
  value = {
    error_rate    = datadog_monitor.error_rate.id
    latency_p99   = datadog_monitor.latency_p99.id
    fargate_cpu   = datadog_monitor.fargate_cpu.id
    jvm_heap      = datadog_monitor.jvm_heap.id
    slo_fast_burn = datadog_monitor.slo_fast_burn.id
    slo_slow_burn = datadog_monitor.slo_slow_burn.id
  }
}

output "slo_id" {
  value = datadog_service_level_objective.availability.id
}
