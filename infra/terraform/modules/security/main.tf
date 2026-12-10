locals {
  app_log_arn  = "arn:aws:logs:${var.region}:${var.account_id}:log-group:/event-platform/${var.name}/*"
  flow_log_arn = "arn:aws:logs:${var.region}:${var.account_id}:log-group:/event-platform/${var.name}/flow:*"
}

resource "aws_security_group" "alb" {
  # checkov:skip=CKV2_AWS_5:compute ALB에 root 출력으로 연결. Checkov 교차 모듈 그래프 분석 한계.
  name        = "${var.name}-alb"
  description = "Public ALB ingress and app-only forwarding"
  vpc_id      = var.vpc_id
}
resource "aws_security_group" "app" {
  # checkov:skip=CKV2_AWS_5:compute Launch Template에 root 출력으로 연결. Checkov 교차 모듈 그래프 분석 한계.
  name        = "${var.name}-app"
  description = "Private app nodes without SSH ingress"
  vpc_id      = var.vpc_id
}
resource "aws_security_group" "db" {
  # checkov:skip=CKV2_AWS_5:database 인스턴스에 root 출력으로 연결. Checkov 교차 모듈 그래프 분석 한계.
  name        = "${var.name}-db"
  description = "PostgreSQL from app nodes only"
  vpc_id      = var.vpc_id
}
resource "aws_security_group" "cache" {
  # checkov:skip=CKV2_AWS_5:P2-P4 cache 모듈에 연결. P0/P1은 캐시 미생성. Checkov 교차 모듈 그래프 분석 한계.
  name        = "${var.name}-cache"
  description = "TLS Valkey from app nodes only"
  vpc_id      = var.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  # checkov:skip=CKV_AWS_260:기본은 HTTPS 리다이렉트 전용. HTTP 시연은 allow_http_demo와 /24 이하 IP 허용 목록 필수.
  for_each          = toset(var.allowed_ingress_cidrs)
  security_group_id = aws_security_group.alb.id
  description       = "HTTPS redirect or explicitly approved HTTP demo"
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}
resource "aws_vpc_security_group_ingress_rule" "https" {
  for_each          = var.https_enabled ? toset(var.allowed_ingress_cidrs) : toset([])
  security_group_id = aws_security_group.alb.id
  description       = "Public HTTPS"
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_ingress_rule" "app" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.alb.id
  description                  = "ALB to frontend and backend liveness proxy"
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_egress_rule" "alb" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.app.id
  description                  = "Forward only to app nodes"
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}

resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.app.id
  description       = "GHCR, S3, SSM, Secrets Manager and CloudWatch via NAT or endpoint"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_ingress_rule" "data" {
  for_each                     = { db = 5432, cache = 6379 }
  security_group_id            = each.key == "db" ? aws_security_group.db.id : aws_security_group.cache.id
  referenced_security_group_id = aws_security_group.app.id
  description                  = "App-only encrypted ${each.key} connection"
  ip_protocol                  = "tcp"
  from_port                    = each.value
  to_port                      = each.value
}
resource "aws_vpc_security_group_egress_rule" "data" {
  for_each                     = { db = 5432, cache = 6379 }
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = each.key == "db" ? aws_security_group.db.id : aws_security_group.cache.id
  description                  = "App to private ${each.key}"
  ip_protocol                  = "tcp"
  from_port                    = each.value
  to_port                      = each.value
}

resource "aws_iam_role" "app" {
  name = "${var.name}-app"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }
  ] })
}
resource "aws_iam_instance_profile" "app" {
  name = "${var.name}-app"
  role = aws_iam_role.app.name
}
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.app.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
resource "aws_iam_role_policy" "app" {
  name = "runtime"
  role = aws_iam_role.app.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Sid = "AppSecretOnly", Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.app_secret_arn },
    { Sid = "ReleaseBundleOnly", Effect = "Allow", Action = ["s3:GetObject"], Resource = "arn:aws:s3:::${var.artifact_bucket_name}/releases/*" },
    { Sid = "RuntimeDecrypt", Effect = "Allow", Action = ["kms:Decrypt"], Resource = concat([var.data_kms_key_arn], var.extra_secret_kms_key_arns) },
    { Sid = "ExistingAppLogs", Effect = "Allow", Action = ["logs:CreateLogStream", "logs:DescribeLogStreams", "logs:PutLogEvents"], Resource = local.app_log_arn },
    { Sid = "LogGroupDiscovery", Effect = "Allow", Action = ["logs:DescribeLogGroups"], Resource = "*" },
    { Sid = "HostMetrics", Effect = "Allow", Action = ["cloudwatch:PutMetricData"], Resource = "*", Condition = { StringEquals = { "cloudwatch:namespace" = "EventPlatform/Host" } } }
  ] })
}

resource "aws_iam_role" "flow" {
  name = "${var.name}-flow"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect    = "Allow", Principal = { Service = "vpc-flow-logs.amazonaws.com" }, Action = "sts:AssumeRole"
    Condition = { StringEquals = { "aws:SourceAccount" = var.account_id }, ArnLike = { "aws:SourceArn" = "arn:aws:ec2:${var.region}:${var.account_id}:vpc-flow-log/*" } }
  }] })
}
resource "aws_iam_role_policy" "flow" {
  name = "flow-log-delivery"
  role = aws_iam_role.flow.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = local.flow_log_arn
  }, { Effect = "Allow", Action = ["logs:DescribeLogGroups"], Resource = "*" }] })
}
