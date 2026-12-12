variable "name" { type = string }
variable "region" { type = string }
variable "account_id" { type = string }
variable "subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "kms_key_arn" { type = string }
variable "engine_version" { type = string }
variable "instance_class" { type = string }
variable "multi_az" { type = bool }
variable "apply_immediately" {
  type    = bool
  default = false
}
variable "deletion_protection" { type = bool }
variable "final_snapshot_identifier" { type = string }
