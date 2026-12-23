# Optional Day 7 logging. No paid custom metrics, alarms or detailed monitoring.
resource "aws_cloudwatch_log_group" "lab" {
  count             = var.enable_cloudwatch_logs ? 1 : 0
  name              = "/hello-ai/day7/${var.repository_name}"
  retention_in_days = 1
  skip_destroy      = false
}

resource "aws_iam_role_policy" "cloudwatch_write" {
  count = var.enable_cloudwatch_logs ? 1 : 0
  name  = "write-only-to-day7-log-group"
  role  = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.lab[0].arn}:log-stream:*"
    }]
  })
}

output "cloudwatch_log_group" {
  value = var.enable_cloudwatch_logs ? aws_cloudwatch_log_group.lab[0].name : ""
}
