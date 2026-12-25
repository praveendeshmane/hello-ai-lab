variable "instance_id" {
  type = string
}

resource "aws_cloudwatch_log_group" "probe" {
  name              = "/hello-ai/extended/${var.instance_id}"
  retention_in_days = 1
}

resource "aws_cloudwatch_log_stream" "probe" {
  name           = "probe"
  log_group_name = aws_cloudwatch_log_group.probe.name
}

resource "aws_cloudwatch_metric_alarm" "cpu" {
  alarm_name          = "hello-ext-${var.instance_id}"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "missing"
  dimensions          = { InstanceId = var.instance_id }
}

output "probe" {
  value = {
    node   = var.instance_id
    group  = aws_cloudwatch_log_group.probe.name
    stream = aws_cloudwatch_log_stream.probe.name
    alarm  = aws_cloudwatch_metric_alarm.cpu.alarm_name
  }
}
