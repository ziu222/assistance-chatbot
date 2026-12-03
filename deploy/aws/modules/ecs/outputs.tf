output "cluster_arn" {
  value = aws_ecs_cluster.this.arn
}

output "alb_dns_name" {
  value = aws_lb.api.dns_name
}

output "app_secret_arn" {
  value = aws_secretsmanager_secret.app.arn
}

output "execution_role_arn" {
  value = aws_iam_role.execution.arn
}

output "task_role_arn" {
  value = aws_iam_role.task.arn
}

output "service_arns" {
  value = [
    aws_ecs_service.api.id,
    aws_ecs_service.worker.id,
    aws_ecs_service.agent_worker.id,
  ]
}
