variable "name_prefix" {
  type = string
}

variable "ami_id" {
  type = string
}

variable "instance_type" {
  type = string
}

variable "volume_size" {
  type = number
}

variable "subnet_id" {
  type = string
}

variable "security_group" {
  type = string
}

variable "instance_profile" {
  type = string
}
