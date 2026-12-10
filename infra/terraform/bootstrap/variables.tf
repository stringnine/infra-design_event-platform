variable "region" {
  type    = string
  default = "ap-northeast-2"
}
variable "name" {
  description = "Must match the lab name for scoped log encryption permissions."
  type        = string
  default     = "campus-link-lab"
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Provide the reviewed account ID."
  }
}
variable "state_bucket_name" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{2,56}$", var.state_bucket_name))
    error_message = "Use a globally unique lowercase bucket name, at most 57 characters."
  }
}
