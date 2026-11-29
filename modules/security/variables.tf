variable "project_name" {
  type = string
}

variable "vpc_id" {
  description = "VPC the security groups belong to"
  type        = string
}

variable "app_port" {
  description = "Port the application listens on"
  type        = number
}

variable "db_port" {
  description = "Port the database listens on"
  type        = number
}

variable "common_tags" {
  type    = map(string)
  default = {}
}