variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "repository_name" {
  type    = string
  default = "hello-ecs"
}

variable "terraform_state_bucket" {
  description = "Globally unique S3 bucket name for this account/environment."
  type        = string
}
