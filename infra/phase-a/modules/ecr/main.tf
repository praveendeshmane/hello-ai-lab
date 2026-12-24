variable "name_prefix" {
  type = string
}

variable "role_name" {
  type = string
}

resource "aws_ecr_repository" "phase_a" {
  name                 = "${var.name_prefix}-api"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_iam_role_policy" "phase_a_pull" {
  name   = "${var.name_prefix}-pull"
  role   = var.role_name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage"
        ]
        Resource = aws_ecr_repository.phase_a.arn
      }
    ]
  })
}

output "phase_a_registry" {
  value = aws_ecr_repository.phase_a.repository_url
}
