output "dns_name" {
  description = "Public address of the load balancer"
  value       = aws_lb.main.dns_name
}

output "target_group_arn" {
  description = "Target group the Auto Scaling Group registers servers into"
  value       = aws_lb_target_group.app.arn
}