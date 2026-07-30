variable "application_name" {
  description = "Logical application name."
  type        = string
  default     = "hello-ecs"
}

variable "repository" {
  description = "Source repository used in resource tags."
  type        = string
  default     = "lucas-marinoto/skills-ia"
}

variable "environment" {
  description = "Deployment environment."
  type        = string

  validation {
    condition     = contains(["dev", "hml", "prod"], var.environment)
    error_message = "environment must be dev, hml or prod."
  }
}

variable "aws_region" {
  description = "AWS region."
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "VPC CIDR."
  type        = string
}

variable "desired_count" {
  description = "Desired ECS tasks."
  type        = number
}

variable "image_tag" {
  description = "Immutable ECR image tag."
  type        = string
}

variable "datadog_api_key_secret_arn" {
  description = "Secrets Manager ARN containing the Datadog API key."
  type        = string
  sensitive   = true
}

variable "datadog_site" {
  description = "Datadog site, such as datadoghq.com or datadoghq.eu."
  type        = string
  default     = "datadoghq.com"
}

variable "deployment_reason" {
  description = "Audit tag describing why this deployment occurred."
  type        = string
  default     = "delivery"
}

variable "allowed_ingress_cidrs" {
  description = "CIDRs allowed to access the public ALB."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "enable_nat_gateway" {
  description = "Create NAT gateway for private Fargate tasks."
  type        = bool
  default     = true
}
