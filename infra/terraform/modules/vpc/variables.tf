variable "project_name" {
  description = "Project identifier used for resource naming and tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "cluster_name" {
  description = "EKS cluster name used in Kubernetes subnet discovery tags"
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block for the isolated MLOps VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "az_count" {
  description = "Number of Availability Zones to span (minimum 2 for EKS)"
  type        = number
  default     = 2
}

variable "single_nat_gateway" {
  description = "Use 1 shared NAT Gateway (cost-optimized) vs. 1 per AZ (high availability)"
  type        = bool
  default     = true
}

variable "flow_log_retention_days" {
  description = "CloudWatch Log Group retention period in days for VPC Flow Logs"
  type        = number
  default     = 30
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

