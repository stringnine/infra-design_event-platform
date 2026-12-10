output "vpc_id" { value = aws_vpc.this.id }
output "public_subnet_ids" { value = [for i in range(2) : aws_subnet.this["public-${i}"].id] }
output "app_subnet_ids" { value = [for i in range(2) : aws_subnet.this["app-${i}"].id] }
output "data_subnet_ids" { value = [for i in range(2) : aws_subnet.this["data-${i}"].id] }
