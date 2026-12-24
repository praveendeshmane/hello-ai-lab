variable "aws_region" {
  type    = string
  default = "ap-south-1"

  validation {
    condition     = var.aws_region == "ap-south-1"
    error_message = "Use ap-south-1 for this lab."
  }
}

variable "project_name" {
  type    = string
  default = "hello-ai"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  type    = string
  default = "10.20.1.0/24"
}

variable "private_subnet_cidr" {
  type    = string
  default = "10.20.2.0/24"
}

variable "instance_type" {
  type    = string
  default = "m7i-flex.large"

  validation {
    condition     = var.instance_type == "m7i-flex.large"
    error_message = "Use m7i-flex.large for this lab."
  }
}

variable "root_volume_size" {
  type    = number
  default = 40

  validation {
    condition     = var.root_volume_size >= 30 && var.root_volume_size <= 40 && floor(var.root_volume_size) == var.root_volume_size
    error_message = "Use 30 to 40 whole GiB for this lab."
  }
}
