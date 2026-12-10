resource "aws_cloudwatch_log_group" "this" {
  # checkov:skip=CKV_AWS_338:단기 과제 로그 14일 보관. 실험 증빙은 정제해 로컬 보존.
  for_each          = toset(["app", "bootstrap", "flow"])
  name              = "/event-platform/${var.name}/${each.value}"
  retention_in_days = 14
  kms_key_id        = var.kms_key_arn
}

resource "aws_flow_log" "this" {
  vpc_id                   = var.vpc_id
  traffic_type             = "ALL"
  log_destination_type     = "cloud-watch-logs"
  log_destination          = aws_cloudwatch_log_group.this["flow"].arn
  iam_role_arn             = var.flow_role_arn
  max_aggregation_interval = 60
}

resource "aws_cloudwatch_metric_alarm" "alb_5xx" {
  alarm_name          = "${var.name}-target-5xx"
  alarm_description   = "Backend target errors; inspect app logs and data dependencies"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_Target_5XX_Count"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  dimensions          = { LoadBalancer = var.alb_arn_suffix }
  alarm_actions       = var.alarm_action_arns
}
resource "aws_cloudwatch_metric_alarm" "healthy" {
  alarm_name          = "${var.name}-healthy-targets"
  alarm_description   = "Healthy app targets below the profile minimum"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 2
  threshold           = var.min_targets
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  actions_enabled     = !var.provision_only
  dimensions          = { LoadBalancer = var.alb_arn_suffix, TargetGroup = var.target_group_arn_suffix }
  alarm_actions       = var.alarm_action_arns
}
resource "aws_cloudwatch_metric_alarm" "db_cpu" {
  alarm_name          = "${var.name}-db-cpu"
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 60
  evaluation_periods  = 3
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "missing"
  dimensions          = { DBInstanceIdentifier = var.db_identifier }
  alarm_actions       = var.alarm_action_arns
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = var.name
  dashboard_body = jsonencode({ widgets = concat([
    { type = "metric", x = 0, y = 0, width = 12, height = 6, properties = {
      title = "ALB requests, target 5xx and healthy hosts", region = var.region, view = "timeSeries", period = 60
      metrics = [
        ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", var.alb_arn_suffix, { stat = "Sum" }],
        ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", var.alb_arn_suffix, { stat = "Sum" }],
        ["AWS/ApplicationELB", "HealthyHostCount", "LoadBalancer", var.alb_arn_suffix, "TargetGroup", var.target_group_arn_suffix, { stat = "Minimum" }]
      ]
    } },
    { type = "metric", x = 12, y = 0, width = 12, height = 6, properties = {
      title = "ASG CPU and DB connections", region = var.region, view = "timeSeries", period = 60
      metrics = [
        ["AWS/EC2", "CPUUtilization", "AutoScalingGroupName", var.asg_name],
        ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", var.db_identifier],
        ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", var.db_identifier]
      ]
    } },
    { type = "metric", x = 0, y = 6, width = 12, height = 6, properties = {
      title   = "Host memory (CloudWatch Agent)", region = var.region, view = "timeSeries", period = 60
      metrics = [[{ expression = "SEARCH('{EventPlatform/Host,InstanceId} MetricName=\"mem_used_percent\"', 'Average', 60)", id = "memory" }]]
    } }
    ], var.cache_enabled ? [{ type = "metric", x = 12, y = 6, width = 12, height = 6, properties = {
      title = "Cache node hits, misses and replica lag (not the application hit ratio)", region = var.region, view = "timeSeries", period = 60
      metrics = concat(
        [for cluster in var.cache_cluster_ids : ["AWS/ElastiCache", "CacheHits", "CacheClusterId", cluster, "CacheNodeId", "0001", { stat = "Sum" }]],
        [for cluster in var.cache_cluster_ids : ["AWS/ElastiCache", "CacheMisses", "CacheClusterId", cluster, "CacheNodeId", "0001", { stat = "Sum" }]],
        [for cluster in var.cache_cluster_ids : ["AWS/ElastiCache", "ReplicationLag", "CacheClusterId", cluster, "CacheNodeId", "0001", { stat = "Average" }]]
      )
  } }] : []) })
}
