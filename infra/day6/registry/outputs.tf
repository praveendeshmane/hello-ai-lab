output "repository_name" {
  value = aws_ecr_repository.lab.name
}

output "repository_url" {
  value = aws_ecr_repository.lab.repository_url
}

output "github_role_arn" {
  value = aws_iam_role.github_publish.arn
}
