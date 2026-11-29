variable "project_name" {
  description = "Prefix used in resource names"
  type        = string
}

variable "vpc_cidr" {
  description = "IP range of the whole VPC"
  type        = string
}

variable "public_subnet_cidrs" {
  type = list(string)
}

variable "private_app_subnet_cidrs" {
  type = list(string)
}

variable "private_db_subnet_cidrs" {
  type = list(string)
}

variable "common_tags" {
  description = "Tags applied to every resource"
  type        = map(string)
  default     = {}
}