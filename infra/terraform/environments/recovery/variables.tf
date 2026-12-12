variable "name" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,59}$", var.name))
    error_message = "A separate recovery identifier is required."
  }
}
variable "restore_time" {
  type = string
  validation {
    condition     = can(timeadd(var.restore_time, "0s"))
    error_message = "A fixed UTC RFC3339 PITR timestamp is required."
  }
}
variable "event_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f-]{36}$", var.event_id))
    error_message = "Synthetic marker event UUID required."
  }
}
variable "dataset_prefix" {
  type = string
  validation {
    condition     = can(regex("^load[a-z0-9]{1,8}$", var.dataset_prefix))
    error_message = "Only the synthetic load cohort is supported."
  }
}
variable "source_config" {
  type = object({
    account_id         = string, vpc_id = string, app_subnet_id = string,
    app_sg_id          = string, db_sg_ids = list(string), db_subnet_group = string,
    db_parameter_group = string, db_identifier = string, db_class = string,
    db_engine          = string, storage_size = number, kms_key_arn = string,
    ami_id             = string, instance_type = string, instance_profile = string,
    alb_arn            = string, alb_sg_id = string, alb_dns = string,
    allowed_cidrs      = list(string), app_secret_arn = string,
    artifact_bucket    = string, bundle_key = string, bundle_sha256 = string,
    log_groups         = map(string)
  })
  validation {
    condition = length(var.source_config.allowed_cidrs) > 0 && alltrue([
      for cidr in var.source_config.allowed_cidrs : can(cidrnetmask(cidr)) && endswith(cidr, "/32")
    ])
    error_message = "Recovery HTTP must retain individual reviewed public IPv4 entries."
  }
}
