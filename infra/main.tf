locals {
  name = "${var.application_name}-${var.environment}"
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)

  tags = {
    Component = "application-runtime"
  }
}

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 6.0"

  name = local.name
  cidr = var.vpc_cidr

  azs             = local.azs
  public_subnets  = [for index, _ in local.azs : cidrsubnet(var.vpc_cidr, 4, index)]
  private_subnets = [for index, _ in local.azs : cidrsubnet(var.vpc_cidr, 4, index + 8)]

  enable_nat_gateway     = var.enable_nat_gateway
  single_nat_gateway     = var.environment != "prod"
  one_nat_gateway_per_az = var.environment == "prod"

  enable_dns_hostnames = true
  enable_dns_support   = true

  public_subnet_tags = {
    "kubernetes.io/role/elb" = "1"
  }

  private_subnet_tags = {
    "kubernetes.io/role/internal-elb" = "1"
  }

  tags = local.tags
}

module "alb_security_group" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "~> 5.0"

  name        = "${local.name}-alb"
  description = "Public HTTP ingress to the application ALB"
  vpc_id      = module.vpc.vpc_id

  ingress_cidr_blocks = var.allowed_ingress_cidrs
  ingress_rules       = ["http-80-tcp"]
  egress_rules        = ["all-all"]

  tags = local.tags
}

module "ecs_security_group" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "~> 5.0"

  name        = "${local.name}-ecs"
  description = "Only the ALB can reach the application container"
  vpc_id      = module.vpc.vpc_id

  ingress_with_source_security_group_id = [
    {
      from_port                = 8080
      to_port                  = 8080
      protocol                 = "tcp"
      description              = "Application traffic from ALB"
      source_security_group_id = module.alb_security_group.security_group_id
    }
  ]

  egress_rules = ["all-all"]
  tags         = local.tags
}

module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "~> 9.0"

  name               = local.name
  load_balancer_type = "application"
  vpc_id             = module.vpc.vpc_id
  subnets            = module.vpc.public_subnets
  security_groups    = [module.alb_security_group.security_group_id]

  enable_deletion_protection = var.environment == "prod"

  listeners = {
    http = {
      port     = 80
      protocol = "HTTP"
      forward = {
        target_group_key = "application"
      }
    }
  }

  target_groups = {
    application = {
      name_prefix          = "app-"
      protocol             = "HTTP"
      port                 = 8080
      target_type          = "ip"
      create_attachment    = false
      deregistration_delay = 30

      health_check = {
        enabled             = true
        path                = "/health"
        port                = "traffic-port"
        healthy_threshold   = 2
        unhealthy_threshold = 3
        timeout             = 5
        interval            = 15
        matcher             = "200-399"
      }
    }
  }

  tags = local.tags
}

data "aws_ecr_repository" "application" {
  name = var.application_name
}

resource "aws_ecs_cluster" "this" {
  name = local.name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  tags = local.tags
}

module "ecs_service" {
  source = "./modules/ecs-service"

  name                        = local.name
  application_name            = var.application_name
  environment                 = var.environment
  cluster_arn                 = aws_ecs_cluster.this.arn
  private_subnet_ids          = module.vpc.private_subnets
  security_group_ids          = [module.ecs_security_group.security_group_id]
  target_group_arn            = module.alb.target_groups["application"].arn
  target_group_full_name      = module.alb.target_groups["application"].arn_suffix
  load_balancer_full_name     = module.alb.arn_suffix
  repository_url              = data.aws_ecr_repository.application.repository_url
  image_tag                   = var.image_tag
  desired_count               = var.desired_count
  datadog_api_key_secret_arn  = var.datadog_api_key_secret_arn
  datadog_site                = var.datadog_site
  aws_region                  = var.aws_region
  deployment_reason           = var.deployment_reason

  depends_on = [module.alb]
}
