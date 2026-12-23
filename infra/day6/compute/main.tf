# Dedicated one-node lab: no inbound rules, no NAT gateway, no load balancer.
data "aws_ecr_repository" "lab" {
  name = var.repository_name
}

data "aws_ecr_image" "release" {
  repository_name = data.aws_ecr_repository.lab.name
  image_digest    = var.image_digest
}

data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "lab" {
  cidr_block           = "10.73.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "hello-ai-day6-vpc" }
}

resource "aws_internet_gateway" "lab" {
  vpc_id = aws_vpc.lab.id
  tags   = { Name = "hello-ai-day6-igw" }
}

resource "aws_subnet" "lab" {
  vpc_id                  = aws_vpc.lab.id
  cidr_block              = "10.73.1.0/24"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = false
  tags                    = { Name = "hello-ai-day6-public" }
}

resource "aws_route_table" "lab" {
  vpc_id = aws_vpc.lab.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.lab.id
  }
  tags = { Name = "hello-ai-day6-route" }
}

resource "aws_route_table_association" "lab" {
  subnet_id      = aws_subnet.lab.id
  route_table_id = aws_route_table.lab.id
}

resource "aws_security_group" "lab" {
  name        = "hello-ai-day6-ssm-only"
  description = "No inbound connections; outbound for SSM, ECR and package installation"
  vpc_id      = aws_vpc.lab.id

  # No ingress. SSM uses outbound connections. This is a learning-lab rule.
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_iam_role" "instance" {
  name = "${var.repository_name}-instance"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "ecr_pull" {
  name = "pull-only-from-lab-repository"
  role = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
        Resource = data.aws_ecr_repository.lab.arn
      }
    ]
  })
}

resource "aws_iam_instance_profile" "lab" {
  name = "${var.repository_name}-instance"
  role = aws_iam_role.instance.name
}

resource "aws_instance" "lab" {
  ami                                  = data.aws_ssm_parameter.al2023.value
  instance_type                        = "t3.small"
  subnet_id                            = aws_subnet.lab.id
  vpc_security_group_ids               = [aws_security_group.lab.id]
  associate_public_ip_address          = true
  iam_instance_profile                 = aws_iam_instance_profile.lab.name
  instance_initiated_shutdown_behavior = "terminate"
  user_data_replace_on_change          = true
  monitoring                          = false

  credit_specification {
    cpu_credits = "standard"
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 16
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/bootstrap.sh.tftpl", {
    region       = var.aws_region
    registry     = split("/", data.aws_ecr_repository.lab.repository_url)[0]
    image_uri    = "${data.aws_ecr_repository.lab.repository_url}@${data.aws_ecr_image.release.id}"
    lab_minutes  = var.lab_minutes
    log_group    = var.enable_cloudwatch_logs ? aws_cloudwatch_log_group.lab[0].name : ""
  })

  depends_on = [
    aws_route_table_association.lab,
    aws_iam_role_policy_attachment.ssm,
    aws_iam_role_policy.ecr_pull,
    aws_iam_role_policy.cloudwatch_write
  ]

  volume_tags = {
    Project = "hello-ai-day6"
    Purpose = "temporary-learning-lab"
    Name    = "hello-ai-day6-root"
  }

  tags = { Name = "hello-ai-day6" }
}
