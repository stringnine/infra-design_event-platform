output "address" { value = aws_elasticache_replication_group.this.primary_endpoint_address }
output "replication_group_id" { value = aws_elasticache_replication_group.this.id }
output "member_clusters" { value = aws_elasticache_replication_group.this.member_clusters }
