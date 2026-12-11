output "kms_key_arn" { value = var.data_kms_key_arn }
output "alb_security_group_id" { value = aws_security_group.alb.id }
output "app_security_group_id" {
  description = "App security group with HTTPS egress ready for bootstrap and SSM."
  value       = aws_security_group.app.id
  depends_on  = [aws_vpc_security_group_egress_rule.https]
}
output "db_security_group_id" { value = aws_security_group.db.id }
output "cache_security_group_id" { value = aws_security_group.cache.id }
output "instance_profile_name" {
  description = "Instance profile with runtime and SSM permissions attached."
  value       = aws_iam_instance_profile.app.name
  depends_on = [
    aws_iam_role_policy.app,
    aws_iam_role_policy_attachment.ssm,
  ]
}
output "flow_role_arn" { value = aws_iam_role.flow.arn }
output "autoscaling_role_arn" { value = var.autoscaling_role_arn }
