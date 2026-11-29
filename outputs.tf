output "alb_dns_name" {
  description = "Public address of the load balancer"
  value       = module.alb.dns_name
}

output "db_endpoint" {
  description = "Private address of the database"
  value       = module.database.endpoint
}

output "db_secret_arn" {
  description = "Secrets Manager secret holding the DB credentials"
  value       = module.database.secret_arn
}