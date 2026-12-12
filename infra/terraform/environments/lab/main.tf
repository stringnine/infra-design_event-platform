locals {
  profiles = {
    P0 = { min = 1, max = 1, scaling = false, cache = false, replicas = 0, multi_az = false, nat = 1 }
    P1 = { min = 2, max = 2, scaling = false, cache = false, replicas = 0, multi_az = false, nat = 1 }
    P2 = { min = 2, max = 2, scaling = false, cache = true, replicas = 0, multi_az = false, nat = 1 }
    P3 = { min = 2, max = 4, scaling = true, cache = true, replicas = 0, multi_az = false, nat = 1 }
    P4 = { min = 2, max = 4, scaling = true, cache = true, replicas = 1, multi_az = true, nat = 2 }
  }
  profile         = local.profiles[var.profile]
  artifact_bucket = "${var.name}-${var.account_id}-${var.region}-artifacts"
  audit_bucket    = "${var.name}-${var.account_id}-${var.region}-logs"
}

module "network" {
  source             = "../../modules/network"
  name               = var.name
  region             = var.region
  availability_zones = var.availability_zones
  nat_count          = local.profile.nat
}

module "security" {
  source                    = "../../modules/security"
  name                      = var.name
  region                    = var.region
  account_id                = var.account_id
  vpc_id                    = module.network.vpc_id
  allowed_ingress_cidrs     = var.allowed_ingress_cidrs
  https_enabled             = var.certificate_arn != null
  app_secret_arn            = var.app_secret_arn
  artifact_bucket_name      = local.artifact_bucket
  extra_secret_kms_key_arns = var.extra_secret_kms_key_arns
  data_kms_key_arn          = var.data_kms_key_arn
  autoscaling_role_arn      = var.autoscaling_service_role_arn
}

module "database" {
  source                    = "../../modules/database"
  name                      = var.name
  region                    = var.region
  account_id                = var.account_id
  subnet_ids                = module.network.data_subnet_ids
  security_group_id         = module.security.db_security_group_id
  kms_key_arn               = module.security.kms_key_arn
  engine_version            = var.db_engine_version
  instance_class            = var.db_instance_class
  multi_az                  = local.profile.multi_az
  apply_immediately         = var.apply_immediately
  deletion_protection       = var.deletion_protection
  final_snapshot_identifier = var.final_snapshot_identifier
}

module "cache" {
  count             = local.profile.cache ? 1 : 0
  source            = "../../modules/cache"
  name              = var.name
  subnet_ids        = module.network.data_subnet_ids
  security_group_id = module.security.cache_security_group_id
  kms_key_arn       = module.security.kms_key_arn
  node_type         = var.cache_node_type
  replicas          = local.profile.replicas
  apply_immediately = var.apply_immediately
  auth_token        = var.cache_auth_token
}

module "compute" {
  source                         = "../../modules/compute"
  name                           = var.name
  region                         = var.region
  vpc_id                         = module.network.vpc_id
  public_subnet_ids              = module.network.public_subnet_ids
  app_subnet_ids                 = module.network.app_subnet_ids
  alb_security_group_id          = module.security.alb_security_group_id
  app_security_group_id          = module.security.app_security_group_id
  instance_profile_name          = module.security.instance_profile_name
  autoscaling_role_arn           = module.security.autoscaling_role_arn
  kms_key_arn                    = module.security.kms_key_arn
  log_bucket_name                = aws_s3_bucket.audit.id
  certificate_arn                = var.certificate_arn
  ami_id                         = var.ami_id
  instance_type                  = var.instance_type
  deletion_protection            = var.deletion_protection
  provision_only                 = var.provision_only
  min_size                       = local.profile.min
  max_size                       = local.profile.max
  autoscaling_enabled            = local.profile.scaling && !var.provision_only
  scaling_metric                 = var.scaling_metric
  cpu_target                     = var.cpu_target
  requests_per_target_per_minute = var.requests_per_target_per_minute
  health_interval                = var.health_interval
  health_grace_period            = var.health_grace_period
  instance_warmup                = var.instance_warmup
  artifact_bucket_name           = aws_s3_bucket.artifacts.id
  bundle_key                     = var.bundle_key
  bundle_sha256                  = var.bundle_sha256
  runtime_config = {
    region        = var.region, app_secret_arn = var.app_secret_arn,
    db_host       = module.database.address, db_name = "event_platform",
    cache_enabled = local.profile.cache, redis_host = local.profile.cache ? module.cache[0].address : "localhost",
    cookie_secure = var.certificate_arn != null, db_pool_size = var.db_pool_size,
    log_groups    = module.observability.log_group_names
  }
  depends_on = [aws_s3_bucket_policy.audit]
}

module "observability" {
  source                  = "../../modules/observability"
  name                    = var.name
  region                  = var.region
  vpc_id                  = module.network.vpc_id
  kms_key_arn             = module.security.kms_key_arn
  flow_role_arn           = module.security.flow_role_arn
  alb_arn_suffix          = module.compute.alb_arn_suffix
  target_group_arn_suffix = module.compute.target_group_arn_suffix
  asg_name                = module.compute.asg_name
  db_identifier           = module.database.identifier
  min_targets             = local.profile.min
  provision_only          = var.provision_only
  alarm_action_arns       = var.alarm_action_arns
  cache_enabled           = local.profile.cache
  cache_cluster_ids       = local.profile.cache ? module.cache[0].member_clusters : toset([])
}
