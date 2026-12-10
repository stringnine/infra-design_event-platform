output "state_bucket_name" { value = aws_s3_bucket.state.id }
output "state_kms_key_arn" { value = aws_kms_key.state.arn }
output "data_kms_key_arn" { value = aws_kms_key.data.arn }
output "autoscaling_service_role_arn" { value = aws_iam_service_linked_role.autoscaling.arn }
