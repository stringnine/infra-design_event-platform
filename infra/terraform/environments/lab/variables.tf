variable "name" {
  type    = string
  default = "campus-link-lab"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,19}$", var.name))
    error_message = "Use 3-20 lowercase letters, digits and hyphens."
  }
}
variable "region" {
  type    = string
  default = "ap-northeast-2"
  validation {
    condition     = var.region == "ap-northeast-2"
    error_message = "This lab is scoped to Seoul."
  }
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Provide the reviewed target account ID."
  }
}
variable "availability_zones" {
  type = list(string)
  validation {
    condition     = length(var.availability_zones) == 2 && length(distinct(var.availability_zones)) == 2 && alltrue([for az in var.availability_zones : can(regex("^ap-northeast-2[a-d]$", az))])
    error_message = "Select two distinct supported Seoul AZs."
  }
}
variable "profile" {
  type    = string
  default = "P0"
  validation {
    condition     = contains(["P0", "P1", "P2", "P3", "P4"], var.profile)
    error_message = "Profile must be P0-P4."
  }
}
variable "provision_only" {
  description = "One SSM preparation node with no app; switch off after DB, secrets and bundle preparation."
  type        = bool
  default     = true
}
variable "ami_id" {
  description = "Reviewed Amazon Linux 2023 x86_64 AMI ID; no latest-AMI lookup."
  type        = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{17}$", var.ami_id))
    error_message = "Provide a reviewed AL2023 x86_64 AMI ID."
  }
}
variable "instance_type" {
  type    = string
  default = "t3.small"
}
variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "db_engine_version" {
  type = string
  validation {
    condition     = can(regex("^17\\.[0-9]+$", var.db_engine_version))
    error_message = "Select a supported PostgreSQL 17 minor version before plan."
  }
}
variable "cache_node_type" {
  type    = string
  default = "cache.t4g.micro"
}
variable "cache_auth_token" {
  description = "P2-P4 only. Same REDIS_PASSWORD as app secret. Sensitive; stored in encrypted remote State by this provider."
  type        = string
  sensitive   = true
  default     = null
  validation {
    condition = contains(["P0", "P1"], var.profile) ? true : (
      var.cache_auth_token == null ? false : can(regex("^[A-Za-z0-9!&#$^<>-]{16,128}$", var.cache_auth_token))
    )
    error_message = "P2-P4 require a supported 16-128 character cache AUTH token through a protected input."
  }
}
variable "app_secret_arn" {
  description = "Existing Secrets Manager JSON: DB_USERNAME, DB_PASSWORD, JWT_SECRET_BASE64 and optional REDIS_PASSWORD."
  type        = string
  validation {
    condition     = startswith(var.app_secret_arn, "arn:aws:secretsmanager:${var.region}:${var.account_id}:secret:")
    error_message = "Provide the reviewed app secret ARN, not its value."
  }
}
variable "extra_secret_kms_key_arns" {
  type    = list(string)
  default = []
}
variable "data_kms_key_arn" {
  description = "Persistent CMK from bootstrap; retained with DB snapshots across lab recreation."
  type        = string
  validation {
    condition     = startswith(var.data_kms_key_arn, "arn:aws:kms:${var.region}:${var.account_id}:key/")
    error_message = "Use the reviewed bootstrap data key from the same account and region."
  }
}
variable "autoscaling_service_role_arn" {
  description = "Account-shared ASG service role managed/imported by protected bootstrap."
  type        = string
  validation {
    condition     = var.autoscaling_service_role_arn == "arn:aws:iam::${var.account_id}:role/aws-service-role/autoscaling.amazonaws.com/AWSServiceRoleForAutoScaling"
    error_message = "Use the same account's reviewed Auto Scaling service-linked role."
  }
}
variable "certificate_arn" {
  type    = string
  default = null
  validation {
    condition     = var.certificate_arn != null || var.allow_http_demo
    error_message = "Supply an ACM certificate or explicitly enable the restricted HTTP demo."
  }
}
variable "domain_name" {
  type    = string
  default = null
  validation {
    condition     = var.certificate_arn == null || var.domain_name != null
    error_message = "HTTPS requires a hostname matching the certificate and a separately configured DNS record."
  }
}
variable "allow_http_demo" {
  description = "Explicit opt-in for virtual-data-only HTTP demo; disallows world-open ingress."
  type        = bool
  default     = false
}
variable "allowed_ingress_cidrs" {
  type    = list(string)
  default = ["0.0.0.0/0"]
  validation {
    condition = length(var.allowed_ingress_cidrs) > 0 && alltrue([for cidr in var.allowed_ingress_cidrs : can(cidrnetmask(cidr))]) && (
      !var.allow_http_demo || alltrue([for cidr in var.allowed_ingress_cidrs : try(tonumber(split("/", cidr)[1]), 0) >= 24])
    )
    error_message = "Use IPv4 CIDRs; HTTP demo requires /24 or narrower allowlisted networks."
  }
}
variable "bundle_key" {
  type = string
  validation {
    condition     = can(regex("^releases/[0-9a-f]{40}/bundle\\.tar\\.gz$", var.bundle_key))
    error_message = "Use an immutable releases/<40-character Git SHA>/bundle.tar.gz key."
  }
}
variable "bundle_sha256" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.bundle_sha256))
    error_message = "Provide the release bundle SHA-256."
  }
}
variable "deletion_protection" {
  type    = bool
  default = true
}
variable "final_snapshot_identifier" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,62}[a-z0-9]$", var.final_snapshot_identifier)) && !strcontains(var.final_snapshot_identifier, "--")
    error_message = "Provide a unique final DB snapshot identifier before apply/destroy."
  }
}
variable "db_pool_size" {
  type    = number
  default = 10
  validation {
    condition     = var.db_pool_size >= 1 && var.db_pool_size <= 20 && floor(var.db_pool_size) == var.db_pool_size
    error_message = "Use 1-20 connections per app and review aggregate DB capacity."
  }
}
variable "scaling_metric" {
  type    = string
  default = "cpu"
  validation {
    condition     = contains(["cpu", "alb"], var.scaling_metric)
    error_message = "Choose cpu or alb."
  }
}
variable "cpu_target" {
  type    = number
  default = 60
  validation {
    condition     = var.cpu_target >= 10 && var.cpu_target <= 90
    error_message = "CPU target must be between 10 and 90 percent."
  }
}
variable "requests_per_target_per_minute" {
  type    = number
  default = 300
  validation {
    condition     = var.requests_per_target_per_minute > 0
    error_message = "ALB scaling target is requests per target per minute, not RPS."
  }
}
variable "health_interval" {
  type    = number
  default = 5
  validation {
    condition     = var.health_interval >= 5 && var.health_interval <= 300
    error_message = "ALB interval must be 5-300 seconds."
  }
}
variable "health_grace_period" {
  type    = number
  default = 300
}
variable "instance_warmup" {
  type    = number
  default = 180
}
variable "apply_immediately" {
  description = "Explicit operator opt-in for immediate DB/cache changes in the short-lived lab."
  type        = bool
  default     = false
}
variable "alarm_action_arns" {
  description = "Optional existing notification targets; empty means alarms/dashboard only, no external notifications."
  type        = list(string)
  default     = []
}
