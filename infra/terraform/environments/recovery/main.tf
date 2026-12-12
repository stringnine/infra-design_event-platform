resource "aws_db_instance" "restore" {
  # checkov:skip=CKV_AWS_157:Temporary Single-AZ restoration timing probe, separate from the source Multi-AZ service.
  # checkov:skip=CKV_AWS_118:Existing monitoring role trusts only the source DB ARN; no source IAM change for a disposable restore.
  # checkov:skip=CKV_AWS_133:Disposable restored DB; source retains seven-day automated backups.
  # checkov:skip=CKV_AWS_226:Pin the source engine for the controlled restoration experiment.
  # checkov:skip=CKV_AWS_293:Explicit cleanup of only this disposable restore after evidence export.
  # checkov:skip=CKV_AWS_353:Temporary restoration measurement uses SQL/API audit and source monitoring, not Performance Insights.
  # checkov:skip=CKV_AWS_129:Disposable DB audited through read-only SQL in the existing encrypted bootstrap log; no new RDS log groups.
  # checkov:skip=CKV2_AWS_30:Reuse source parameter group with statement/body logging disabled; record aggregate audit results only.
  identifier = var.name
  restore_to_point_in_time {
    source_db_instance_identifier = var.source_config.db_identifier
    restore_time                  = var.restore_time
  }
  instance_class                      = var.source_config.db_class
  engine                              = "postgres"
  engine_version                      = var.source_config.db_engine
  allocated_storage                   = var.source_config.storage_size
  storage_type                        = "gp3"
  storage_encrypted                   = true
  kms_key_id                          = var.source_config.kms_key_arn
  manage_master_user_password         = true
  master_user_secret_kms_key_id       = var.source_config.kms_key_arn
  iam_database_authentication_enabled = true
  db_subnet_group_name                = var.source_config.db_subnet_group
  parameter_group_name                = var.source_config.db_parameter_group
  vpc_security_group_ids              = var.source_config.db_sg_ids
  publicly_accessible                 = false
  multi_az                            = false
  backup_retention_period             = 0
  auto_minor_version_upgrade          = false
  copy_tags_to_snapshot               = true
  deletion_protection                 = false
  skip_final_snapshot                 = true
  delete_automated_backups            = true
  apply_immediately                   = true
  lifecycle {
    precondition {
      condition     = var.name != var.source_config.db_identifier && startswith(var.name, "${var.source_config.db_identifier}-restore-")
      error_message = "Never use the source DB identifier for the restoration target."
    }
  }
}

resource "aws_instance" "app" {
  ami                         = var.source_config.ami_id
  instance_type               = var.source_config.instance_type
  subnet_id                   = var.source_config.app_subnet_id
  vpc_security_group_ids      = [var.source_config.app_sg_id]
  iam_instance_profile        = var.source_config.instance_profile
  associate_public_ip_address = false
  ebs_optimized               = true
  monitoring                  = true
  user_data_replace_on_change = true
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }
  root_block_device {
    encrypted             = true
    kms_key_id            = var.source_config.kms_key_arn
    volume_size           = 20
    volume_type           = "gp3"
    delete_on_termination = true
  }
  user_data = join("\n", [templatefile("${path.module}/../../modules/compute/user-data.sh.tftpl", {
    region         = "ap-northeast-2", bucket = var.source_config.artifact_bucket,
    bundle_key     = var.source_config.bundle_key, bundle_sha256 = var.source_config.bundle_sha256,
    provision_only = false,
    runtime_config = jsonencode({
      region        = "ap-northeast-2", app_secret_arn = var.source_config.app_secret_arn,
      db_host       = aws_db_instance.restore.address, db_name = "event_platform",
      cache_enabled = false, redis_host = "localhost", cookie_secure = false,
      db_pool_size  = 5, log_groups = var.source_config.log_groups
    }),
    cloudwatch_config = jsonencode({
      agent = { region = "ap-northeast-2", run_as_user = "root" },
      logs = { logs_collected = { files = { collect_list = [
        { file_path = "/var/log/cloud-init-output.log", log_group_name = var.source_config.log_groups.bootstrap, log_stream_name = "{instance_id}" }
      ] } } }
    })
    }), "dnf install -y postgresql17",
    "export RECOVERY_EVENT_ID='${var.event_id}' RECOVERY_DATASET_PREFIX='${var.dataset_prefix}'",
    "python3 - <<'RECOVERY_AUDIT_PY'", file("${path.module}/audit.py"), "RECOVERY_AUDIT_PY"
  ])
  tags = { Name = var.name, Role = "recovery-verifier" }
}

resource "aws_lb_target_group" "recovery" {
  # checkov:skip=CKV_AWS_378:Existing IP-restricted HTTP experiment, private SG-restricted ALB to app route.
  name_prefix          = "rcv-"
  port                 = 8080
  protocol             = "HTTP"
  target_type          = "instance"
  vpc_id               = var.source_config.vpc_id
  deregistration_delay = 30
  health_check {
    path                = "/healthz/alb"
    protocol            = "HTTP"
    matcher             = "200"
    interval            = 5
    timeout             = 3
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
}
resource "aws_lb_target_group_attachment" "recovery" {
  target_group_arn = aws_lb_target_group.recovery.arn
  target_id        = aws_instance.app.id
  port             = 8080
}
resource "aws_lb_listener" "recovery" {
  # checkov:skip=CKV_AWS_2:Approved temporary HTTP recovery port, restricted to the source allowlist.
  # checkov:skip=CKV_AWS_103:No HTTPS listener in the approved short-lived HTTP experiment.
  load_balancer_arn = var.source_config.alb_arn
  port              = 8081
  protocol          = "HTTP"
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.recovery.arn
  }
}
resource "aws_vpc_security_group_ingress_rule" "recovery" {
  for_each          = toset(var.source_config.allowed_cidrs)
  security_group_id = var.source_config.alb_sg_id
  description       = "Temporary recovery application from reviewed operator IP"
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 8081
  to_port           = 8081
}
