output "recovery_db_identifier" { value = aws_db_instance.restore.identifier }
output "recovery_db_address" { value = aws_db_instance.restore.address }
output "recovery_instance_id" { value = aws_instance.app.id }
output "recovery_target_group_arn" { value = aws_lb_target_group.recovery.arn }
output "recovery_service_url" { value = "http://${var.source_config.alb_dns}:8081" }
output "source_db_identifier" { value = var.source_config.db_identifier }
output "restore_time" { value = var.restore_time }
output "bootstrap_log_group" { value = var.source_config.log_groups.bootstrap }
