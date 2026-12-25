terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
variable "account" {
  type = string
}
variable "guardrail_arn" {
  type    = string
  default = ""
}
variable "guardrail_version" {
  type    = string
  default = ""
}
provider "aws" {
  region              = "ap-south-1"
  allowed_account_ids = [var.account]
  default_tags {
    tags = { Project = "hello-ai", Phase = "B", Environment = "dev" }
  }
}
locals {
  name    = "hello-ai-phase-b-dev"
  runtime = "arn:aws:bedrock:ap-south-1::foundation-model/"
  guarded = var.guardrail_arn != ""
}
resource "aws_dynamodb_table" "lab" {
  name         = local.name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"
  attribute {
    name = "id"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}
resource "aws_cloudwatch_log_group" "lab" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 1
}
resource "aws_iam_role" "lab" {
  name = local.name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}
resource "aws_iam_role_policy" "lab" {
  name = local.name
  role = aws_iam_role.lab.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([
      { Effect = "Allow", Action = ["bedrock:InvokeModel"], Resource = ["${local.runtime}openai.gpt-oss-20b-1:0", "${local.runtime}amazon.titan-embed-text-v2:0"] },
      { Effect = "Allow", Action = ["dynamodb:GetItem", "dynamodb:PutItem"], Resource = [aws_dynamodb_table.lab.arn] },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = ["${aws_cloudwatch_log_group.lab.arn}:*"] }
    ], local.guarded ? [{ Effect = "Allow", Action = ["bedrock:ApplyGuardrail"], Resource = [var.guardrail_arn] }] : [])
  })
}
resource "aws_lambda_function" "lab" {
  function_name    = local.name
  runtime          = "python3.12"
  role             = aws_iam_role.lab.arn
  handler          = "engine.handler"
  filename         = "runtime.zip"
  source_code_hash = filebase64sha256("runtime.zip")
  memory_size      = 256
  timeout          = 85
  depends_on       = [aws_iam_role_policy.lab]
  environment {
    variables = {
      TABLE                     = aws_dynamodb_table.lab.name
      PHASE_B_GUARDRAIL_ARN     = var.guardrail_arn
      PHASE_B_GUARDRAIL_VERSION = var.guardrail_version
    }
  }
  lifecycle {
    precondition {
      condition     = local.guarded ? (can(regex("^arn:aws:bedrock:ap-south-1:${var.account}:guardrail/[a-z0-9]+$", var.guardrail_arn)) && can(regex("^[1-9][0-9]*$", var.guardrail_version))) : var.guardrail_version == ""
      error_message = "Use an existing Mumbai guardrail ARN from this account and a numeric version, or leave both empty."
    }
  }
}
resource "aws_cloudwatch_metric_alarm" "lab" {
  alarm_name          = "${local.name}-errors"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.lab.function_name }
  statistic           = "Sum"
  period              = 60
  threshold           = 1
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
}
output "function_arn" {
  value = aws_lambda_function.lab.arn
}
