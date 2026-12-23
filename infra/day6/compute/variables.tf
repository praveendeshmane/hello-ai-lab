variable "aws_region" {
  type        = string
  default     = "ap-northeast-1"
  description = "Same approved region as the ECR repository."
}

variable "aws_account_id" {
  type        = string
  description = "Explicit account guard."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Enter the intended 12-digit AWS account ID."
  }
}

variable "repository_name" {
  type    = string
  default = "hello-ai-day6"
  validation {
    condition     = can(regex("^hello-ai-day6[a-z0-9-]*$", var.repository_name))
    error_message = "Use a dedicated name starting with hello-ai-day6."
  }
}

variable "image_digest" {
  type        = string
  description = "Published SHA256 image digest copied from ECR; never use latest."
  validation {
    condition     = can(regex("^sha256:[0-9a-f]{64}$", var.image_digest))
    error_message = "Enter an ECR image digest: sha256 followed by 64 lowercase hex characters."
  }
}

variable "lab_minutes" {
  type        = number
  default     = 120
  description = "Best-effort in-guest automatic shutdown limit; manual cleanup is still required."
  validation {
    condition     = var.lab_minutes >= 30 && var.lab_minutes <= 120 && floor(var.lab_minutes) == var.lab_minutes
    error_message = "Use an integer 30–120 minutes."
  }
}

variable "enable_cloudwatch_logs" {
  type        = bool
  default     = false
  description = "Optional Day 7 CloudWatch log forwarding; enable only after cost approval."
}
