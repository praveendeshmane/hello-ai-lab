output "instance_id" {
  value = aws_instance.lab.id
}

output "deployed_image" {
  value = "${data.aws_ecr_repository.lab.repository_url}@${data.aws_ecr_image.release.id}"
}

output "vpc_id" {
  value = aws_vpc.lab.id
}
