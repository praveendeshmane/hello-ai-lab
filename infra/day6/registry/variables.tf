variable "aws_region" {
  type        = string
  default     = "ap-northeast-1"
  description = "Confirm this region and its costs before applying."
}

variable "aws_account_id" {
  type        = string
  description = "Explicit 12-digit account guard, obtained via STS."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Enter the intended 12-digit AWS account ID."
  }
}

variable "github_repository" {
  type        = string
  description = "Exact GitHub OWNER/REPO, with main as the release branch."
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "Use OWNER/REPO (without URL or wildcard)."
  }
}

variable "repository_name" {
  type        = string
  default     = "hello-ai-day6"
  description = "Dedicated ECR registry repository for this lab only."
  validation {
    condition     = can(regex("^hello-ai-day6[a-z0-9-]*$", var.repository_name))
    error_message = "Use a dedicated name starting with hello-ai-day6."
  }
}
