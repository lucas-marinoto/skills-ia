output "application_url" {
  description = "Public application URL."
  value       = "http://${module.alb.dns_name}"
}

output "ecr_repository_url" {
  description = "ECR repository URL."
  value       = data.aws_ecr_repository.application.repository_url
}

output "ecs_cluster_name" {
  value = aws_ecs_cluster.this.name
}

output "ecs_service_name" {
  value = module.ecs_service.service_name
}

output "task_definition_arn" {
  value = module.ecs_service.task_definition_arn
}
