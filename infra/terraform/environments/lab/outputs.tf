output "profile" { value = var.profile }
output "provision_only" { value = var.provision_only }
output "alb_dns_name" { value = module.compute.alb_dns_name }
output "service_url" { value = var.certificate_arn == null ? "http://${module.compute.alb_dns_name}" : "https://${var.domain_name}" }
output "asg_name" { value = module.compute.asg_name }
output "db_address" { value = module.database.address }
output "db_master_secret_arn" {
  description = "Operator-only DB initialization; app role cannot read this secret."
  value       = module.database.master_secret_arn
}
output "artifact_bucket_name" { value = aws_s3_bucket.artifacts.id }
output "log_bucket_name" { value = aws_s3_bucket.audit.id }
output "kms_key_arn" { value = module.security.kms_key_arn }
