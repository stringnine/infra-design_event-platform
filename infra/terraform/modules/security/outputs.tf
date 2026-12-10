output "kms_key_arn" { value = var.data_kms_key_arn }
output "alb_security_group_id" { value = aws_security_group.alb.id }
output "app_security_group_id" { value = aws_security_group.app.id }
output "db_security_group_id" { value = aws_security_group.db.id }
output "cache_security_group_id" { value = aws_security_group.cache.id }
output "instance_profile_name" { value = aws_iam_instance_profile.app.name }
output "flow_role_arn" { value = aws_iam_role.flow.arn }
output "autoscaling_role_arn" { value = var.autoscaling_role_arn }
