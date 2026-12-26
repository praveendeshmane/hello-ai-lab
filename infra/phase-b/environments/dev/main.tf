terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
variable "region" {
  type = string
  validation {
    condition     = contains(["ap-south-1", "us-east-1"], var.region)
    error_message = "Choose ap-south-1 or us-east-1."
  }
}
variable "model" {
  type = string
  validation {
    condition     = contains(["qwen.qwen3-32b-v1:0", "amazon.nova-micro-v1:0", "amazon.nova-lite-v1:0"], var.model)
    error_message = "Unsupported model."
  }
}
variable "rates" {
  type    = map(string)
  default = {}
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
  region              = var.region
  allowed_account_ids = [var.account]
  default_tags {
    tags = { Project = "hello-ai", Phase = "B", Environment = "dev" }
  }
}
locals {
  name    = "hello-ai-phase-b-dev"
  runtime = "arn:aws:bedrock:${var.region}::foundation-model/"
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
      { Effect = "Allow", Action = ["bedrock:InvokeModel"], Resource = ["${local.runtime}${var.model}", "${local.runtime}amazon.titan-embed-text-v2:0"] },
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
  timeout          = 150
  depends_on       = [aws_iam_role_policy.lab]
  environment {
    variables = {
      PHASE_B_REGION            = var.region
      PHASE_B_MODEL             = var.model
      PHASE_B_INPUT_USD_M       = lookup(var.rates, "PHASE_B_INPUT_USD_M", "")
      PHASE_B_OUTPUT_USD_M      = lookup(var.rates, "PHASE_B_OUTPUT_USD_M", "")
      PHASE_B_EMBED_USD_M       = lookup(var.rates, "PHASE_B_EMBED_USD_M", "")
      TABLE                     = aws_dynamodb_table.lab.name
      PHASE_B_GUARDRAIL_ARN     = var.guardrail_arn
      PHASE_B_GUARDRAIL_VERSION = var.guardrail_version
    }
  }
  lifecycle {
    precondition {
      condition     = var.region == "us-east-1" || var.model == "qwen.qwen3-32b-v1:0"
      error_message = "This lab only supports Nova in us-east-1."
    }
    precondition {
      condition     = local.guarded ? (can(regex("^arn:aws:bedrock:${var.region}:${var.account}:guardrail/[a-z0-9]+$", var.guardrail_arn)) && can(regex("^[1-9][0-9]*$", var.guardrail_version))) : var.guardrail_version == ""
      error_message = "Use an existing same-region guardrail ARN from this account and a numeric version, or leave both empty."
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
