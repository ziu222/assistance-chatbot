# Atlas AWS Production Terraform Blueprint

Modular Terraform Infrastructure-as-Code for running Atlas on **AWS** (`ap-southeast-1`, Singapore) behind Cloudflare and Vercel.

## Architecture

- **`modules/network`:** VPC (`10.20.0.0/16`), 2 public subnets (ALB), 2 private subnets (ECS, RDS, ElastiCache), NAT Gateway, encrypted VPC Flow Logs, and strict 3-tier security groups (`ALB -> ECS -> Data`).
- **`modules/database`:** Multi-AZ **RDS PostgreSQL 17** (KMS-encrypted, IAM auth, Performance Insights, Secrets Manager managed master password) + Multi-AZ **ElastiCache Redis 7** (encryption in transit and at rest).
- **`modules/ecs`:** **ECS Fargate** cluster (Container Insights enabled), HTTPS-only ALB (TLS 1.3, drop invalid headers), KMS-encrypted Secrets Manager & CloudWatch Logs, and 3 Fargate services sharing one immutable GHCR image (`api`, `worker`, `agent-worker`) with `readonlyRootFilesystem = true`.
- **`modules/github-oidc`:** Keyless **GitHub Actions OIDC** IAM role scoped strictly to `main` (zero static AWS access keys).

## Validation in CI (`$0`)

Every pull request touching `deploy/` runs `.github/workflows/infra.yml`:
- `terraform fmt -check -recursive`
- `terraform init -backend=false && terraform validate`
- `tflint --recursive`
- `trivy config --severity HIGH,CRITICAL --exit-code 1`

## Deploying to an AWS Account

```bash
cd deploy/aws/environments/prod
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your ACM certificate ARN and domains
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```
