output "vpc_id" {
  description = "ID of the isolated MLOps VPC"
  value       = aws_vpc.this.id
}

output "public_subnet_ids" {
  description = "List of public subnet IDs across Availability Zones"
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "List of private subnet IDs for EKS nodes, KFP pipelines, and KServe predictors"
  value       = aws_subnet.private[*].id
}

