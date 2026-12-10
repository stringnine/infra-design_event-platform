resource "aws_lb" "this" {
  # checkov:skip=CKV2_AWS_28:WAF는 과제 기본 범위 밖. SG·TLS·ALB 지표를 사용하며 상용화 대안으로 기록.
  name                       = var.name
  load_balancer_type         = "application"
  internal                   = false
  security_groups            = [var.alb_security_group_id]
  subnets                    = var.public_subnet_ids
  enable_deletion_protection = var.deletion_protection
  drop_invalid_header_fields = true
  desync_mitigation_mode     = "strictest"
  access_logs {
    bucket  = var.log_bucket_name
    prefix  = "alb"
    enabled = true
  }
}

resource "aws_lb_target_group" "this" {
  # checkov:skip=CKV_AWS_378:TLS는 ALB에서 종료. ALB→Nginx는 Private App 서브넷·SG 제한 HTTP이며 내부 TLS는 후속 강화 사항.
  name                 = var.name
  port                 = 8080
  protocol             = "HTTP"
  target_type          = "instance"
  vpc_id               = var.vpc_id
  deregistration_delay = 30
  health_check {
    path                = "/healthz/alb"
    protocol            = "HTTP"
    matcher             = "200"
    interval            = var.health_interval
    timeout             = 3
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
}

resource "aws_lb_listener" "http" {
  # checkov:skip=CKV_AWS_2:HTTP 시연은 별도 동의·허용 IP 제한 조건에서만 가능. 기본 HTTPS 구성은 443과 80 리다이렉트 사용.
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type             = var.certificate_arn != null ? "redirect" : "forward"
    target_group_arn = var.certificate_arn == null ? aws_lb_target_group.this.arn : null
    dynamic "redirect" {
      for_each = var.certificate_arn == null ? [] : [1]
      content {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }
  }
}

resource "aws_lb_listener" "https" {
  count             = var.certificate_arn != null ? 1 : 0
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.this.arn
  }
}

resource "aws_launch_template" "this" {
  name_prefix   = "${var.name}-"
  image_id      = var.ami_id
  instance_type = var.instance_type
  ebs_optimized = true
  iam_instance_profile { name = var.instance_profile_name }
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }
  monitoring { enabled = true }
  network_interfaces {
    associate_public_ip_address = false
    security_groups             = [var.app_security_group_id]
    delete_on_termination       = true
  }
  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      encrypted             = true
      kms_key_id            = var.kms_key_arn
      volume_type           = "gp3"
      volume_size           = 20
      delete_on_termination = true
    }
  }
  tag_specifications {
    resource_type = "instance"
    tags          = { Name = var.name }
  }
  tag_specifications {
    resource_type = "volume"
    tags          = { Name = var.name }
  }
  user_data = base64encode(templatefile("${path.module}/user-data.sh.tftpl", {
    region         = var.region, bucket = var.artifact_bucket_name,
    bundle_key     = var.bundle_key, bundle_sha256 = var.bundle_sha256,
    runtime_config = jsonencode(var.runtime_config),
    provision_only = var.provision_only,
    cloudwatch_config = jsonencode({
      agent = { region = var.region, run_as_user = "root" }
      metrics = {
        namespace         = "EventPlatform/Host", append_dimensions = { InstanceId = "$${aws:InstanceId}" }
        metrics_collected = { mem = { measurement = ["mem_used_percent"], metrics_collection_interval = 60 } }
      }
      logs = { logs_collected = { files = { collect_list = [
        { file_path = "/var/log/cloud-init-output.log", log_group_name = "/event-platform/${var.name}/bootstrap", log_stream_name = "{instance_id}" }
      ] } } }
    })
  }))
}

resource "aws_autoscaling_group" "this" {
  name                      = var.name
  service_linked_role_arn   = var.autoscaling_role_arn
  min_size                  = var.provision_only ? 1 : var.min_size
  desired_capacity          = var.provision_only ? 1 : var.min_size
  max_size                  = var.provision_only ? 1 : var.max_size
  vpc_zone_identifier       = var.app_subnet_ids
  health_check_type         = var.provision_only ? "EC2" : "ELB"
  health_check_grace_period = var.health_grace_period
  default_instance_warmup   = var.instance_warmup
  target_group_arns         = [aws_lb_target_group.this.arn]
  launch_template {
    id      = aws_launch_template.this.id
    version = tostring(aws_launch_template.this.latest_version)
  }
  instance_refresh {
    strategy = "Rolling"
    preferences {
      min_healthy_percentage = var.min_size == 1 ? 0 : 50
      instance_warmup        = var.instance_warmup
      skip_matching          = true
      auto_rollback          = true
    }
  }
  tag {
    key                 = "Name"
    value               = var.name
    propagate_at_launch = true
  }
  lifecycle {
    ignore_changes = [desired_capacity]
  }
}

resource "aws_autoscaling_policy" "this" {
  count                  = var.autoscaling_enabled ? 1 : 0
  name                   = "${var.name}-${var.scaling_metric}"
  autoscaling_group_name = aws_autoscaling_group.this.name
  policy_type            = "TargetTrackingScaling"
  target_tracking_configuration {
    target_value = var.scaling_metric == "cpu" ? var.cpu_target : var.requests_per_target_per_minute
    predefined_metric_specification {
      predefined_metric_type = var.scaling_metric == "cpu" ? "ASGAverageCPUUtilization" : "ALBRequestCountPerTarget"
      resource_label         = var.scaling_metric == "alb" ? "${aws_lb.this.arn_suffix}/${aws_lb_target_group.this.arn_suffix}" : null
    }
  }
}
