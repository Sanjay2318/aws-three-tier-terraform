output "alb_dns_name" {
  description = "Public address of the load balancer"
  value       = aws_lb.main.dns_name
}

output "db_endpoint" {
  description = "Private address of the database"
  value       = aws_db_instance.main.address
}

output "db_secret_arn" {
  description = "Secrets Manager secret holding the DB credentials"
  value       = aws_db_instance.main.master_user_secret[0].secret_arn
}