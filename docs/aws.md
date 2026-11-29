# Running the radar on AWS (study project, not deployed)

The GitHub workflow is the production path. `infra/aws/` is an infrastructure-as-code study
for the AWS Certified Developer – Associate and Solutions Architect – Associate exams: the same
weekly collect on AWS Lambda, triggered by EventBridge, data and site in S3, the site served
by CloudFront. **Nothing has been deployed**: there is no AWS account configured for this
project.

```
EventBridge Scheduler (cron Mon 09:00 UTC)
        │
        ▼
Lambda (container image, arm64, 1 GB, 15 min) ── reads/writes ──► S3 data bucket (versioned)
        │                                                          data/*.json, history/
        └── uploads site/ ──► S3 site bucket (private) ◄── OAC ── CloudFront (HTTPS) ◄── users
```

| File | What it is |
|---|---|
| `infra/aws/template.yaml` | AWS SAM template: buckets, function, schedule, log group, CloudFront + OAC |
| `infra/aws/Dockerfile` | Lambda container image (Python 3.13 arm64 base image + `uv`) |
| `infra/aws/handler.py` | Entry point: S3 → `/tmp` → `radar collect` → `radar build-site` → S3 |

Validated locally with `sam validate --lint` (SAM CLI 1.174.1, run through `uvx`; no
credentials needed beyond dummy ones for the region lookup).

## How to deploy (when there is an account)

1. Create an IAM user or SSO profile with permission to deploy CloudFormation, then
   `aws configure sso` (or `aws configure`).
2. Install the SAM CLI (`brew install aws-sam-cli` or `uvx --from aws-sam-cli sam`) and
   have Docker running (the function is a container image).
3. From `infra/aws/`:
   ```bash
   sam build
   sam deploy --guided   # stack name, region (e.g. sa-east-1), confirm the IAM changes
   ```
   `--guided` creates an ECR repository for the image and saves the answers in
   `samconfig.toml`.
4. Seed the data bucket with the current history once:
   `aws s3 sync data/ s3://<DataBucketName>/data/ --exclude radar.db`.
5. Run it by hand the first time: `sam remote invoke CollectFunction` and read the logs
   with `sam logs -n CollectFunction --tail`.
6. Optional AI key: store it in Secrets Manager and pass its ARN as `DeepseekSecretArn`.
7. To remove everything: `sam delete` (empty the buckets first; versioned buckets keep
   old versions until deleted).

Known limits of this design:

- Lambda stops at 15 minutes. A full collect takes about 10 minutes today, so
  `RADAR_SOURCE_TIMEOUT` is set to 600 s per source. If it grows, the next step is a Step
  Functions map (one Lambda per source) or an ECS Fargate task.
- The image copies `config/` next to the handler, which points `RADAR_CONFIG_DIR` at it
  (the aggregator list is read from there).

## Estimated monthly cost

Assumptions: one run per week (≈4.3 runs/month), ≈600 s per run, 1 GB arm64, ≈100 MB of data
with versions, ≈500 MB image, a few thousand page views. Prices are on-demand list prices in
USD; check the AWS Pricing Calculator before deploying.

| Piece | Usage per month | Cost |
|---|---|---|
| Lambda (arm64, 1 GB) | ≈2,600 GB-s, 5 requests | $0 in the free tier (≈ $0.03 without it) |
| EventBridge Scheduler | 5 invocations | $0 (14 M free per month) |
| S3 (data + site) | ≈0.2 GB, a few thousand PUT/GET | ≈ $0.01–0.02 |
| ECR (image storage) | ≈0.5 GB | ≈ $0.05 |
| CloudFront | < 10 GB out, < 100k requests | $0 (1 TB and 10 M requests free per month) |
| CloudWatch Logs | < 50 MB, 30-day retention | ≈ $0.03 |
| Secrets Manager (optional) | 1 secret | $0.40 |
| **Total** | | **≈ US$ 0.10 without the secret, ≈ US$ 0.50 with it** |

## What each piece is worth for the exams

| Piece | Developer – Associate (DVA) | Solutions Architect – Associate (SAA) |
|---|---|---|
| Lambda container image, memory/timeout, `/tmp`, env vars | limits (15 min, 10 GB image, /tmp up to 10 GB), packaging, cold starts | when Lambda vs. Fargate vs. EC2 |
| EventBridge Scheduler (cron, retry policy) | event sources for Lambda | event-driven, decoupled design |
| SAM (`Transform`, `sam build/deploy`, policy templates like `S3CrudPolicy`) | SAM and CloudFormation are core DVA topics | IaC, CloudFormation stacks |
| IAM execution role, least privilege, Secrets Manager | credentials never in code, `GetSecretValue` | least privilege, secrets vs. Parameter Store |
| S3 versioning, lifecycle, encryption, Block Public Access | SDK use (`upload_file`, paginators) | storage classes, lifecycle, data protection |
| CloudFront + Origin Access Control on a private bucket | caching, HTTPS redirect | OAC instead of a public bucket, edge locations, price classes |
| CloudWatch Logs retention | `sam logs`, troubleshooting | cost control and observability |
| Cost table above | — | cost-optimized pillar of the Well-Architected Framework |
