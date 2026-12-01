variable "project_name" {
  type = string
}

variable "instance_type" {
  type = string
}

variable "asg_min" {
  type = number
}

variable "asg_desired" {
  type = number
}

variable "asg_max" {
  type = number
}

variable "private_app_subnet_ids" {
  description = "Subnets the app servers launch into"
  type        = list(string)
}

variable "app_sg_id" {
  description = "Security group attached to the app servers"
  type        = string
}

variable "target_group_arn" {
  description = "Load balancer target group the servers register into"
  type        = string
}

variable "db_secret_arn" {
  description = "Secrets Manager secret the servers may read"
  type        = string
}

variable "common_tags" {
  type    = map(string)
  default = {}
}

variable "app_port" {
  description = "Port the app listens on"
  type        = number
}

variable "db_endpoint" {
  description = "Private address of the database"
  type        = string
}