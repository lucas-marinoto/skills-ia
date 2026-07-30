output "repository_url" {
  value = module.ecr.repository_url
}

output "terraform_state_bucket" {
  value = module.terraform_state.s3_bucket_id
}
