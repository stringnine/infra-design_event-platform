output "vpc_id" { value = aws_vpc.this.id }
output "public_subnet_ids" { value = [for i in range(2) : aws_subnet.this["public-${i}"].id] }
output "app_subnet_ids" {
  description = "Private app subnets with outbound routes and the S3 endpoint ready."
  value       = [for i in range(2) : aws_subnet.this["app-${i}"].id]
  depends_on = [
    aws_route.internet,
    aws_route.nat,
    aws_route_table_association.this,
    aws_vpc_endpoint.s3,
  ]
}
output "data_subnet_ids" { value = [for i in range(2) : aws_subnet.this["data-${i}"].id] }
