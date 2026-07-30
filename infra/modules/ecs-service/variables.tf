variable "name" {
  type = string
}

variable "application_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "cluster_arn" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "security_group_ids" {
  type = list(string)
}

variable "target_group_arn" {
  type = string
}

variable "target_group_full_name" {
  type = string
}

variable "load_balancer_full_name" {
  type = string
}

variable "repository_url" {
  type = string
}

variable "image_tag" {
  type = string
}

variable "desired_count" {
  type = number
}

variable "datadog_api_key_secret_arn" {
  type      = string
  sensitive = true
}

variable "datadog_site" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "deployment_reason" {
  type = string
}

variable "task_cpu" {
  type    = number
  default = 1024
}

variable "task_memory" {
  type    = number
  default = 2048
}

variable "datadog_agent_image" {
  type    = string
  default = "public.ecr.aws/datadog/agent:7.79.1"
}

variable "firelens_image" {
  type    = string
  default = "public.ecr.aws/aws-observability/aws-for-fluent-bit:3.0.0"
}

variable "log_retention_days" {
  type    = number
  default = 30
}
