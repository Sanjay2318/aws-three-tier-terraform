variable "project_name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "public_subnet_ids" {
  description = "Subnets the load balancer is placed in"
  type        = list(string)
}

variable "security_group_id" {
  description = "Security group attached to the load balancer"
  type        = string
}

variable "app_port" {
  description = "Port the targets listen on"
  type        = number
}

variable "common_tags" {
  type    = map(string)
  default = {}
}

variable "health_check_path" {
  description = "Path the load balancer requests to check a server is alive"
  type        = string
  default     = "/"
}