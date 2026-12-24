# Phase A infrastructure
environments/dev is the Terraform root. Compute owns the encrypted root disk. Local-path claims live on that disk. Monitoring uses systemd. Separate disk and CloudWatch modules were not deployed.
The ecr module owns the repository and node pull policy. Keep both moved blocks in environments/dev/registry.tf. Terraform 1.1+ is needed for moved blocks. Keep phase_a_registry as a root output. The GitHub publisher role remains separate.
After moving modules run terraform init -backend=false -lockfile=readonly and terraform validate from environments/dev. Provider downloads can require internet. Never commit state, plan files or terraform.tfvars. Do not run apply as a migration test. A retired environment would propose new resources.
