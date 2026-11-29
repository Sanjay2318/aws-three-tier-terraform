output "alb_dns_name" {
  description = "Public address of the load balancer"
  value       = aws_lb.main.dns_name
}