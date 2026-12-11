resource "aws_s3_bucket" "artifacts" {
  # checkov:skip=CKV_AWS_144:서울 단일 리전 과제. 교차 리전 DR·전송 비용은 범위 밖이며 버전 관리 사용.
  # checkov:skip=CKV2_AWS_62:객체 이벤트 소비자 없음. 명시적 릴리스·로그·버전 관리로 감사.
  bucket        = local.artifact_bucket
  force_destroy = false
}
resource "aws_s3_bucket" "audit" {
  # checkov:skip=CKV_AWS_144:서울 단일 리전 과제. 로그 교차 리전 복제는 범위 밖.
  # checkov:skip=CKV2_AWS_62:로그 수신 전용이며 객체 이벤트 소비자 없음.
  # checkov:skip=CKV_AWS_18:로그 수신 전용 버킷의 자기 자신 로깅 루프 제외. 앱 번들 버킷은 이 버킷으로 로깅.
  # checkov:skip=CKV_AWS_145:ALB access log 호환을 위해 로그 버킷만 SSE-S3 사용. State·번들·DB·EBS는 KMS 사용.
  bucket        = local.audit_bucket
  force_destroy = false
}
locals {
  buckets = { artifacts = aws_s3_bucket.artifacts.id, audit = aws_s3_bucket.audit.id }
}
resource "aws_s3_bucket_public_access_block" "this" {
  for_each                = local.buckets
  bucket                  = each.value
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_ownership_controls" "this" {
  for_each = local.buckets
  bucket   = each.value
  rule { object_ownership = "BucketOwnerEnforced" }
}
resource "aws_s3_bucket_versioning" "this" {
  for_each = local.buckets
  bucket   = each.value
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    blocked_encryption_types = ["SSE-C"]
    bucket_key_enabled       = true
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = module.security.kms_key_arn
    }
  }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "audit" {
  bucket = aws_s3_bucket.audit.id
  rule {
    blocked_encryption_types = ["SSE-C"]
    bucket_key_enabled       = false
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_lifecycle_configuration" "this" {
  for_each = local.buckets
  bucket   = each.value
  rule {
    id     = "old-versions-and-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload { days_after_initiation = 7 }
    noncurrent_version_expiration { noncurrent_days = 30 }
  }
  depends_on = [aws_s3_bucket_versioning.this]
}
resource "aws_s3_bucket_logging" "artifacts" {
  bucket        = aws_s3_bucket.artifacts.id
  target_bucket = aws_s3_bucket.audit.id
  target_prefix = "s3/artifacts/"
}
resource "aws_s3_bucket_policy" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Sid      = "DenyInsecureTransport", Effect = "Deny", Principal = "*", Action = "s3:*"
    Resource = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"], Condition = { Bool = { "aws:SecureTransport" = "false" } }
  }] })
}
resource "aws_s3_bucket_policy" "audit" {
  bucket = aws_s3_bucket.audit.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    {
      Sid      = "DenyInsecureTransport", Effect = "Deny", Principal = "*", Action = "s3:*"
      Resource = [aws_s3_bucket.audit.arn, "${aws_s3_bucket.audit.arn}/*"], Condition = { Bool = { "aws:SecureTransport" = "false" } }
    },
    {
      Sid       = "ALBLogDelivery", Effect = "Allow", Principal = { Service = "logdelivery.elasticloadbalancing.amazonaws.com" }, Action = "s3:PutObject"
      Resource  = "${aws_s3_bucket.audit.arn}/alb/AWSLogs/${var.account_id}/*"
      Condition = { StringEquals = { "aws:SourceAccount" = var.account_id }, ArnLike = { "aws:SourceArn" = "arn:aws:elasticloadbalancing:${var.region}:${var.account_id}:loadbalancer/*" } }
    },
    {
      Sid       = "S3AccessLogs", Effect = "Allow", Principal = { Service = "logging.s3.amazonaws.com" }, Action = "s3:PutObject"
      Resource  = "${aws_s3_bucket.audit.arn}/s3/*"
      Condition = { StringEquals = { "aws:SourceAccount" = var.account_id }, ArnEquals = { "aws:SourceArn" = aws_s3_bucket.artifacts.arn } }
    }
  ] })
}
