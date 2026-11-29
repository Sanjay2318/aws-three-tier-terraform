variable "project_name" {
  type = string
}

variable "private_db_subnet_ids" {
  description = "Subnets the database may be placed in (at least two AZs)"
  type        = list(string)
}

variable "db_sg_id" {
  description = "Security group attached to the database"
  type        = string
}

variable "engine_version" {
  description = "MySQL engine version"
  type        = string
  default     = "8.0"
}

variable "common_tags" {
  type    = map(string)
  default = {}
}