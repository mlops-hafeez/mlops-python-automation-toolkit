variable "cluster_name" {
  description = "Name of the Amazon EKS cluster"
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes control plane version"
  type        = string
  default     = "1.30"
}

variable "vpc_id" {
  description = "VPC ID where the EKS cluster will be deployed"
  type        = string
}

variable "private_subnet_ids" {
  description = "Private subnet IDs for EKS control plane ENIs and managed node groups"
  type        = list(string)
}

variable "public_access_cidrs" {
  description = "Restricted CIDR blocks permitted to reach the public EKS API endpoint (never 0.0.0.0/0 in prod)"
  type        = list(string)
  default     = ["203.0.113.0/24"]
}

variable "cpu_instance_types" {
  description = "EC2 instance types for the general CPU system & pipeline node group"
  type        = list(string)
  default     = ["m6i.large"]
}

variable "gpu_instance_types" {
  description = "EC2 instance types for the GPU model inference node group"
  type        = list(string)
  default     = ["g5.xlarge"]
}

variable "enable_gpu_node_group" {
  description = "Whether to provision the dedicated GPU inference node group"
  type        = bool
  default     = true
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

