# AWS AgentCore Deployment — Dev Preparation

This document captures the first deployment path for the Finance Analyst Assistant backend.

## Target environment

| Item | Value |
|---|---|
| AWS account | `465273937288` |
| AWS region | `us-west-2` |
| Application name | `finance-analyst-assistant` |
| Stage | `dev` |
| Backend runtime port | `8080` |
| Health endpoint | `/health` |
| Main assistant endpoint | `POST /api/assistant/query` |
| Direct earnings-call endpoint | `POST /api/agents/earnings-call-summariser` |

## Important secret rule

Do not commit API keys or AWS credentials to Git.

Runtime secrets should live in AWS Secrets Manager, not in the Docker image.

Recommended secret name:

```text
/finance-analyst-assistant/dev/app-env
```

Recommended secret JSON:

```json
{
  "GEMINI_API_KEY": "replace-with-real-value",
  "ALPHA_VANTAGE_API_KEY": "replace-with-real-value",
  "MODEL_PROVIDER": "gemini",
  "TRANSCRIPT_PROVIDER": "alpha_vantage",
  "TICKER_PROVIDER": "yfinance",
  "PERIOD_PROVIDER": "yfinance",
  "GEMINI_MODEL_ID": "gemini-1.5-flash",
  "APP_ENV": "dev",
  "APP_NAME": "Finance Analyst Assistant",
  "API_CORS_ORIGINS": "http://localhost:5173"
}
```

`yfinance` does not require an API key. It still can be rate-limited in practice, so the app should avoid unnecessary calls.

## Local validation before AWS

From the repository root:

```bash
cd server
uv run pytest
```

Run the backend locally without Docker:

```bash
cd server
PYTHONPATH=. uv run --project server uvicorn app.main:app --app-dir server --host 0.0.0.0 --port 8080
```

Health check:

```bash
curl http://localhost:8080/health
```

Expected shape:

```json
{
  "status": "ok",
  "app": "Finance Analyst Assistant",
  "environment": "development"
}
```

## Build the Docker image locally

The Dockerfile is stored at `server/Dockerfile`, but the build context must be the repository root because the backend imports shared packages from `config/` and `utils/`.

From the repository root:

```bash
docker build -f server/Dockerfile -t finance-analyst-assistant:dev .
```

Run it locally with environment variables from `.env`:

```bash
docker run --rm -p 8080:8080 --env-file .env finance-analyst-assistant:dev
```

If you do not want to use `.env`, pass only the required values manually:

```bash
docker run --rm -p 8080:8080 \
  -e APP_ENV=dev \
  -e APP_NAME="Finance Analyst Assistant" \
  -e MODEL_PROVIDER=gemini \
  -e TRANSCRIPT_PROVIDER=alpha_vantage \
  -e TICKER_PROVIDER=yfinance \
  -e PERIOD_PROVIDER=yfinance \
  -e GEMINI_API_KEY="replace-with-real-value" \
  -e ALPHA_VANTAGE_API_KEY="replace-with-real-value" \
  finance-analyst-assistant:dev
```

Container health check:

```bash
curl http://localhost:8080/health
```

## Push image to Amazon ECR

Set shell variables:

```bash
export AWS_REGION=us-west-2
export AWS_ACCOUNT_ID=465273937288
export APP_NAME=finance-analyst-assistant
export IMAGE_TAG=v0.1.0
```

Create the ECR repository once:

```bash
aws ecr create-repository \
  --repository-name "$APP_NAME" \
  --region "$AWS_REGION"
```

Login Docker to ECR:

```bash
aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
```

Build and tag:

```bash
docker build -f server/Dockerfile -t "$APP_NAME:$IMAGE_TAG" .
docker tag "$APP_NAME:$IMAGE_TAG" "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG"
docker tag "$APP_NAME:$IMAGE_TAG" "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:dev"
```

Push:

```bash
docker push "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG"
docker push "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:dev"
```

## Create the dev app secret

Use the AWS console for the first secret if you want to avoid real keys appearing in shell history.

CLI shape:

```bash
aws secretsmanager create-secret \
  --name /finance-analyst-assistant/dev/app-env \
  --description "Finance Analyst Assistant dev runtime environment" \
  --secret-string file://app-env.dev.secret.json \
  --region us-west-2
```

`app-env.dev.secret.json` should be local only and must not be committed.

## AgentCore runtime purpose

AWS AgentCore runtime is the AWS-managed place where this agent backend will run. For the first deployment, the expected shape is a containerized FastAPI backend:

```text
AgentCore runtime
  -> Docker image from ECR
  -> FastAPI app on port 8080
  -> orchestrator runtime
  -> earnings-call summariser runtime
```

No duplicate agent logic should be implemented for AgentCore. If AgentCore later requires a handler-style adapter instead of HTTP, add a small adapter that calls the existing orchestrator runtime.

## First AWS deployment checklist

```text
[ ] Tests pass locally
[ ] Docker image builds locally
[ ] Docker container runs locally
[ ] /health works locally in container
[ ] ECR repository exists
[ ] Image pushed to ECR with immutable version tag
[ ] Secrets Manager secret exists
[ ] Runtime role can read the app secret
[ ] Runtime role can write CloudWatch logs
[ ] AgentCore runtime points to the ECR image
[ ] Deployed /health works
[ ] Deployed /api/assistant/query works
```

## Network recommendation for dev

For the first dev deployment, avoid a custom VPC unless AgentCore requires it. The backend needs outbound internet access for Gemini, Alpha Vantage, and Yahoo/yfinance calls.

If a private VPC is used later, configure outbound internet access through NAT or another approved egress path.
