output "asg_name" {
  description = "Name of the Auto Scaling Group"
  value       = aws_autoscaling_group.app.name
}

output "app_role_name" {
  description = "IAM role attached to the app servers"
  value       = aws_iam_role.app.name
}