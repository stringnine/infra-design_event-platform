variable "name" { type = string }
variable "subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "kms_key_arn" { type = string }
variable "node_type" { type = string }
variable "replicas" { type = number }
variable "apply_immediately" {
  type    = bool
  default = false
}
variable "auth_token" {
  type      = string
  sensitive = true
}
