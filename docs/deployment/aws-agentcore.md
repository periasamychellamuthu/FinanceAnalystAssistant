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

If package download fails with timeout from `files.pythonhosted.org`, retry the same command. The Dockerfile already sets a longer `uv` timeout, one-at-a-time downloads, and multiple retries because dependencies like `langchain-google-genai` can occasionally fail due to network timeouts.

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
  -e GEMINI_MODEL_ID="gemini-1.5-flash" \
  -e ALPHA_VANTAGE_API_KEY="replace-with-real-value" \
  finance-analyst-assistant:dev
```

Container health check:

```bash
curl http://localhost:8080/health
```

## Push image to Amazon ECR

Amazon ECR is AWS's Docker image storage. The goal of this step is:

```text
local Docker image -> ECR repository -> AgentCore can run that image
```

Run these commands from the repository root.

### 1. Set shell variables

```bash
export AWS_REGION=us-west-2
export AWS_ACCOUNT_ID=465273937288
export APP_NAME=finance-analyst-assistant
export IMAGE_TAG=v0.1.0
```

Explanation:

| Command | Meaning |
|---|---|
| `export AWS_REGION=us-west-2` | Stores the AWS region in a variable so the same value can be reused. |
| `export AWS_ACCOUNT_ID=465273937288` | Stores the AWS account ID. ECR image URLs include the account ID. |
| `export APP_NAME=finance-analyst-assistant` | Stores the ECR repository/app name. |
| `export IMAGE_TAG=v0.1.0` | Stores the image version tag. This lets us identify exactly which app version was pushed. |

These variables only exist in the current terminal session. If a new terminal is opened, set them again.

### 2. Confirm AWS identity

```bash
aws sts get-caller-identity
```

Explanation:

This checks which AWS account the CLI is currently using. Confirm the returned account is:

```text
465273937288
```

If the account is different, stop before creating or pushing resources.

### 3. Create the ECR repository

```bash
aws ecr create-repository \
  --repository-name "$APP_NAME" \
  --region "$AWS_REGION"
```

Explanation:

| Part | Meaning |
|---|---|
| `aws ecr create-repository` | Creates a Docker image repository in Amazon ECR. |
| `--repository-name "$APP_NAME"` | Uses `finance-analyst-assistant` as the repository name. |
| `--region "$AWS_REGION"` | Creates it in `us-west-2`. |

Run this only once. If AWS says the repository already exists, that is okay. Continue to the next step.

### 4. Login Docker to ECR

```bash
aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
```

Explanation:

This allows local Docker to push images into your AWS ECR account.

| Part | Meaning |
|---|---|
| `aws ecr get-login-password` | Gets a temporary ECR login password from AWS. |
| `--region "$AWS_REGION"` | Gets the password for `us-west-2`. |
| `|` | Sends the password into the next command without printing it. |
| `docker login` | Logs Docker into the ECR registry. |
| `--username AWS` | ECR uses the username `AWS`. |
| `--password-stdin` | Reads the password safely from the previous command. |
| `$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com` | This is your private ECR registry URL. |

Expected output:

```text
Login Succeeded
```

### 5. Build the Docker image

```bash
docker build -f server/Dockerfile -t "$APP_NAME:$IMAGE_TAG" .
```

Explanation:

| Part | Meaning |
|---|---|
| `docker build` | Builds a Docker image from the project code. |
| `-f server/Dockerfile` | Uses the backend Dockerfile. |
| `-t "$APP_NAME:$IMAGE_TAG"` | Names the local image `finance-analyst-assistant:v0.1.0`. |
| `.` | Uses the repository root as the build context. This is required because the backend imports `config/` and `utils/`. |

After this, the image exists only on your machine.

### 6. Tag the image for ECR

```bash
docker tag "$APP_NAME:$IMAGE_TAG" "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG"
docker tag "$APP_NAME:$IMAGE_TAG" "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:dev"
```

Explanation:

Docker needs the image name to include the ECR registry URL before it can push to AWS.

| Tag | Purpose |
|---|---|
| `v0.1.0` | Fixed version tag. Good for rollback and release tracking. |
| `dev` | Moving dev tag. Good for the current development deployment. |

Both tags point to the same local image.

### 7. Push the image to ECR

```bash
docker push "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG"
docker push "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:dev"
```

Explanation:

| Command | Meaning |
|---|---|
| First `docker push` | Uploads the fixed release tag, for example `v0.1.1`. This tag should not move after release. Use it for rollback and exact deployment tracking. |
| Second `docker push` | Uploads or updates the moving `dev` tag. This always represents the latest dev image you want to test. |

Simple example:

```text
v0.1.1 = exact version image
dev    = latest dev image pointer
```

AgentCore should normally run the fixed version tag, for example `v0.1.1`, so we know exactly what code is deployed.

After this step, AWS can access the image from ECR.

### 8. Confirm the image exists

```bash
aws ecr describe-images \
  --repository-name "$APP_NAME" \
  --region "$AWS_REGION"
```

Explanation:

This lists the images in the ECR repository. Confirm these tags exist:

```text
v0.1.0
dev
```

## Create the dev app secret

Secrets Manager stores runtime values that must not be committed to Git or baked into the Docker image.

Recommended secret name:

```text
/finance-analyst-assistant/dev/app-env
```

### 1. Set secret variables

```bash
export AWS_REGION=us-west-2
export APP_NAME=finance-analyst-assistant
export STAGE=dev
export SECRET_NAME=/$APP_NAME/$STAGE/app-env
```

Explanation:

| Variable | Meaning |
|---|---|
| `AWS_REGION` | AWS region where the secret will be created. |
| `APP_NAME` | Application/resource name. |
| `STAGE` | Deployment environment. Here it is `dev`. |
| `SECRET_NAME` | Final Secrets Manager path: `/finance-analyst-assistant/dev/app-env`. |

### 2. Create a temporary local secret file

```bash
nano /tmp/finance-assistant-secret.json
```

Paste this JSON and replace the real key values:

```json
{
  "GEMINI_API_KEY": "replace-with-real-gemini-key",
  "GEMINI_MODEL_ID": "gemini-1.5-flash",
  "ALPHA_VANTAGE_API_KEY": "replace-with-real-alpha-vantage-key",
  "MODEL_PROVIDER": "gemini",
  "TRANSCRIPT_PROVIDER": "alpha_vantage",
  "TICKER_PROVIDER": "yfinance",
  "PERIOD_PROVIDER": "yfinance",
  "APP_ENV": "dev",
  "APP_NAME": "Finance Analyst Assistant",
  "API_CORS_ORIGINS": "http://localhost:5173"
}
```

Explanation:

| Key | Meaning |
|---|---|
| `GEMINI_API_KEY` | API key used by the Gemini model provider. |
| `GEMINI_MODEL_ID` | Gemini model name the app should use, for example `gemini-1.5-flash`. |
| `ALPHA_VANTAGE_API_KEY` | API key used to fetch earnings-call transcripts. |
| `MODEL_PROVIDER` | Selects the model provider implementation. |
| `TRANSCRIPT_PROVIDER` | Selects transcript provider. |
| `TICKER_PROVIDER` | Uses `yfinance` for ticker resolution. |
| `PERIOD_PROVIDER` | Uses `yfinance` for period resolution. |
| `APP_ENV` | Runtime environment label. |
| `APP_NAME` | Display/runtime app name. |
| `API_CORS_ORIGINS` | Allowed frontend origin for local dev. Update after frontend deployment. |

`yfinance` does not need an API key.

### 3. Create the secret in AWS

```bash
aws secretsmanager create-secret \
  --name "$SECRET_NAME" \
  --description "Finance Analyst Assistant dev app environment" \
  --secret-string file:///tmp/finance-assistant-secret.json \
  --region "$AWS_REGION"
```

Explanation:

| Part | Meaning |
|---|---|
| `aws secretsmanager create-secret` | Creates a new secret in AWS Secrets Manager. |
| `--name "$SECRET_NAME"` | Uses `/finance-analyst-assistant/dev/app-env`. |
| `--description` | Human-readable description in AWS. |
| `--secret-string file://...` | Uploads the JSON file content as the secret value. |
| `--region "$AWS_REGION"` | Creates it in `us-west-2`. |

If the secret already exists, update it instead:

```bash
aws secretsmanager update-secret \
  --secret-id "$SECRET_NAME" \
  --secret-string file:///tmp/finance-assistant-secret.json \
  --region "$AWS_REGION"
```

### 4. Verify the secret metadata

```bash
aws secretsmanager describe-secret \
  --secret-id "$SECRET_NAME" \
  --region "$AWS_REGION"
```

This confirms the secret exists. It does not print the secret values.

### 5. Delete the temporary local secret file

```bash
rm /tmp/finance-assistant-secret.json
```

This is important because the file contains real API keys and should not stay on the laptop.

## Create IAM role for AgentCore runtime

This IAM role is used by AgentCore while running the backend container.

It allows AgentCore to:

```text
pull Docker image from ECR
read app config from Secrets Manager
write logs to CloudWatch
```

### 1. Set IAM variables

```bash
export AWS_REGION=us-west-2
export AWS_ACCOUNT_ID=465273937288
export APP_NAME=finance-analyst-assistant
export STAGE=dev
export ROLE_NAME=finance-analyst-assistant-agentcore-dev-role
```

Explanation:

| Variable | Meaning |
|---|---|
| `AWS_REGION` | AWS region where resources exist. |
| `AWS_ACCOUNT_ID` | Your AWS account ID. |
| `APP_NAME` | ECR repository/app name. |
| `STAGE` | Environment name, here `dev`. |
| `ROLE_NAME` | IAM role name AgentCore will use. |

### 2. Create trust policy

```bash
cat > /tmp/agentcore-trust-policy.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "bedrock-agentcore.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF
```

Explanation:

This says:

```text
AWS Bedrock AgentCore is allowed to use this IAM role.
```

Without this trust policy, AgentCore cannot assume the role.

### 3. Create the IAM role

```bash
aws iam create-role \
  --role-name "$ROLE_NAME" \
  --assume-role-policy-document file:///tmp/agentcore-trust-policy.json
```

Explanation:

| Part | Meaning |
|---|---|
| `aws iam create-role` | Creates a new IAM role. |
| `--role-name` | Uses `finance-analyst-assistant-agentcore-dev-role`. |
| `--assume-role-policy-document` | Attaches the trust policy created above. |

If the role already exists, continue to the permission policy step.

### 4. Create runtime permission policy

Important: use `<<EOF`, not `<<'EOF'`, because variables must be converted into real AWS values.

```bash
cat > /tmp/agentcore-runtime-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadAppSecret",
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue"
      ],
      "Resource": "arn:aws:secretsmanager:${AWS_REGION}:${AWS_ACCOUNT_ID}:secret:/${APP_NAME}/${STAGE}/app-env-*"
    },
    {
      "Sid": "GetEcrAuthToken",
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken"
      ],
      "Resource": "*"
    },
    {
      "Sid": "ReadEcrImage",
      "Effect": "Allow",
      "Action": [
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchCheckLayerAvailability"
      ],
      "Resource": "arn:aws:ecr:${AWS_REGION}:${AWS_ACCOUNT_ID}:repository/${APP_NAME}"
    },
    {
      "Sid": "WriteCloudWatchLogs",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "*"
    }
  ]
}
EOF
```

Explanation:

| Policy block | Meaning |
|---|---|
| `ReadAppSecret` | Allows reading `/finance-analyst-assistant/dev/app-env` from Secrets Manager. |
| `GetEcrAuthToken` | Allows AWS to authenticate with ECR. |
| `ReadEcrImage` | Allows pulling the Docker image from ECR. |
| `WriteCloudWatchLogs` | Allows writing backend logs to CloudWatch. |

Check the generated file:

```bash
cat /tmp/agentcore-runtime-policy.json
```

Confirm it contains real values like `us-west-2` and `465273937288`, not `$AWS_REGION`.

### 5. Attach permission policy to role

```bash
aws iam put-role-policy \
  --role-name "$ROLE_NAME" \
  --policy-name finance-analyst-assistant-agentcore-dev-policy \
  --policy-document file:///tmp/agentcore-runtime-policy.json
```

Explanation:

This attaches the permission policy directly to the AgentCore runtime role.

### 6. Verify role

```bash
aws iam get-role --role-name "$ROLE_NAME"
```

Save the `Arn` value. It should look like:

```text
arn:aws:iam::465273937288:role/finance-analyst-assistant-agentcore-dev-role
```

### 7. Delete local temp policy files

```bash
rm /tmp/agentcore-trust-policy.json
rm /tmp/agentcore-runtime-policy.json
```

These files are not needed after the role and policy are created.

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

## After ECR push: what comes next

Once the image is pushed to ECR, the Docker packaging part is complete.

Next order:

```text
1. Confirm image exists in ECR
2. Confirm Secrets Manager secret exists
3. Confirm IAM runtime role exists
4. Create AgentCore runtime using ECR image + IAM role
5. Create AgentCore endpoint
6. Test deployed runtime
```

The most important values needed for AgentCore are:

```text
Container image URI:
465273937288.dkr.ecr.us-west-2.amazonaws.com/finance-analyst-assistant:v0.1.1

Runtime role ARN:
arn:aws:iam::465273937288:role/finance-analyst-assistant-agentcore-dev-role

Secret name:
/finance-analyst-assistant/dev/app-env
```

## Create AgentCore runtime

Important: AgentCore runtime names allow letters, numbers, and underscores. Use underscores, not hyphens.

Runtime name:

```text
finance_analyst_assistant_dev
```

### 1. Set runtime variables

```bash
export AWS_REGION=us-west-2
export AWS_ACCOUNT_ID=465273937288
export APP_NAME=finance-analyst-assistant
export STAGE=dev
export IMAGE_TAG=v0.1.1
export RUNTIME_NAME=finance_analyst_assistant_dev
export ROLE_NAME=finance-analyst-assistant-agentcore-dev-role
export ROLE_ARN=arn:aws:iam::465273937288:role/finance-analyst-assistant-agentcore-dev-role
export SECRET_NAME=/$APP_NAME/$STAGE/app-env
export CONTAINER_URI=$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG
```

Explanation:

| Variable | Meaning |
|---|---|
| `IMAGE_TAG` | Docker image version AgentCore should run. Use the latest pushed deployment image. |
| `RUNTIME_NAME` | AgentCore runtime name. Underscores are used because hyphens are not allowed. |
| `ROLE_ARN` | IAM role AgentCore uses to pull image, read secret, and write logs. |
| `SECRET_NAME` | Secrets Manager path read by the app at startup. |
| `CONTAINER_URI` | Full ECR image URI. |

### 2. Create AgentCore runtime

```bash
aws bedrock-agentcore-control create-agent-runtime \
  --agent-runtime-name "$RUNTIME_NAME" \
  --agent-runtime-artifact "containerConfiguration={containerUri=$CONTAINER_URI}" \
  --role-arn "$ROLE_ARN" \
  --network-configuration "networkMode=PUBLIC" \
  --protocol-configuration "serverProtocol=HTTP" \
  --environment-variables "APP_SECRET_NAME=$SECRET_NAME,AWS_REGION=$AWS_REGION,AWS_DEFAULT_REGION=$AWS_REGION" \
  --description "Finance Analyst Assistant dev runtime" \
  --tags "app=$APP_NAME,stage=$STAGE" \
  --region "$AWS_REGION"
```

Explanation:

| Part | Meaning |
|---|---|
| `create-agent-runtime` | Creates the AWS-managed runtime for the backend agent. |
| `--agent-runtime-name` | Names the runtime. |
| `--agent-runtime-artifact` | Points AgentCore to the ECR Docker image. |
| `--role-arn` | Gives AgentCore permission to access required AWS services. |
| `networkMode=PUBLIC` | Keeps first dev deployment simple with outbound internet access. |
| `serverProtocol=HTTP` | Tells AgentCore this container serves HTTP requests. |
| `APP_SECRET_NAME` | Tells the app which Secrets Manager secret to load. |
| `AWS_REGION` | Region used by AWS SDK inside the container. |
| `--tags` | Adds metadata for tracking resources. |

Save these values from the output:

```text
agentRuntimeId
agentRuntimeArn
agentRuntimeVersion
status
```

### 3. Check runtime status

```bash
aws bedrock-agentcore-control get-agent-runtime \
  --agent-runtime-id "replace-with-agent-runtime-id" \
  --region "$AWS_REGION"
```

Wait until status is ready/active before creating endpoint.

### 4. Create runtime endpoint

```bash
aws bedrock-agentcore-control create-agent-runtime-endpoint \
  --agent-runtime-id "replace-with-agent-runtime-id" \
  --name dev \
  --agent-runtime-version "replace-with-agent-runtime-version" \
  --description "Dev endpoint for Finance Analyst Assistant" \
  --tags "app=$APP_NAME,stage=$STAGE" \
  --region "$AWS_REGION"
```

Explanation:

The runtime is the deployed container. The endpoint is the callable entry point for that runtime version.

### 5. Verify endpoint

```bash
aws bedrock-agentcore-control get-agent-runtime-endpoint \
  --agent-runtime-id "replace-with-agent-runtime-id" \
  --endpoint-name dev \
  --region "$AWS_REGION"
```

Save the endpoint details from the output for testing.

## Fallback deployment: AWS App Runner

Use this path if AgentCore quota is not available yet.

App Runner runs the same ECR Docker image as a normal HTTP web service.

```text
ECR image -> AWS App Runner -> FastAPI backend
```

### App Runner roles

App Runner needs two roles:

| Role | Purpose |
|---|---|
| Access role | Allows App Runner to pull the private ECR image. |
| Instance role | Allows the running app container to read Secrets Manager. |

### 1. Set variables

```bash
export AWS_REGION=us-west-2
export AWS_ACCOUNT_ID=465273937288
export APP_NAME=finance-analyst-assistant
export STAGE=dev
export IMAGE_TAG=v0.1.1
export SERVICE_NAME=finance-analyst-assistant-dev
export SECRET_NAME=/$APP_NAME/$STAGE/app-env
export CONTAINER_URI=$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$APP_NAME:$IMAGE_TAG
export APPRUNNER_ECR_ACCESS_ROLE=finance-analyst-assistant-apprunner-ecr-access-role
export APPRUNNER_INSTANCE_ROLE=finance-analyst-assistant-apprunner-instance-role
```

### 2. Create ECR access role

```bash
cat > /tmp/apprunner-ecr-trust-policy.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "build.apprunner.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

aws iam create-role \
  --role-name "$APPRUNNER_ECR_ACCESS_ROLE" \
  --assume-role-policy-document file:///tmp/apprunner-ecr-trust-policy.json

aws iam attach-role-policy \
  --role-name "$APPRUNNER_ECR_ACCESS_ROLE" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess
```

Explanation:

```text
This role lets App Runner download the Docker image from private ECR.
```

### 3. Create App Runner instance role

```bash
cat > /tmp/apprunner-instance-trust-policy.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "tasks.apprunner.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

aws iam create-role \
  --role-name "$APPRUNNER_INSTANCE_ROLE" \
  --assume-role-policy-document file:///tmp/apprunner-instance-trust-policy.json
```

Explanation:

```text
This role is used by the running backend container.
```

### 4. Allow instance role to read app secret

```bash
cat > /tmp/apprunner-instance-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadAppSecret",
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue"
      ],
      "Resource": "arn:aws:secretsmanager:${AWS_REGION}:${AWS_ACCOUNT_ID}:secret:/${APP_NAME}/${STAGE}/app-env-*"
    }
  ]
}
EOF

aws iam put-role-policy \
  --role-name "$APPRUNNER_INSTANCE_ROLE" \
  --policy-name finance-analyst-assistant-apprunner-instance-policy \
  --policy-document file:///tmp/apprunner-instance-policy.json
```

Explanation:

```text
The app starts with APP_SECRET_NAME and reads real API keys from Secrets Manager.
```

### 5. Get role ARNs

```bash
export APPRUNNER_ECR_ACCESS_ROLE_ARN=$(aws iam get-role \
  --role-name "$APPRUNNER_ECR_ACCESS_ROLE" \
  --query 'Role.Arn' \
  --output text)

export APPRUNNER_INSTANCE_ROLE_ARN=$(aws iam get-role \
  --role-name "$APPRUNNER_INSTANCE_ROLE" \
  --query 'Role.Arn' \
  --output text)

echo "$APPRUNNER_ECR_ACCESS_ROLE_ARN"
echo "$APPRUNNER_INSTANCE_ROLE_ARN"
```

### 6. Create App Runner service

```bash
aws apprunner create-service \
  --service-name "$SERVICE_NAME" \
  --source-configuration "{\"AuthenticationConfiguration\":{\"AccessRoleArn\":\"$APPRUNNER_ECR_ACCESS_ROLE_ARN\"},\"ImageRepository\":{\"ImageIdentifier\":\"$CONTAINER_URI\",\"ImageRepositoryType\":\"ECR\",\"ImageConfiguration\":{\"Port\":\"8080\",\"RuntimeEnvironmentVariables\":{\"APP_SECRET_NAME\":\"$SECRET_NAME\",\"AWS_REGION\":\"$AWS_REGION\",\"AWS_DEFAULT_REGION\":\"$AWS_REGION\"}}},\"AutoDeploymentsEnabled\":false}" \
  --instance-configuration "{\"Cpu\":\"1 vCPU\",\"Memory\":\"2 GB\",\"InstanceRoleArn\":\"$APPRUNNER_INSTANCE_ROLE_ARN\"}" \
  --region "$AWS_REGION"
```

Save from output:

```text
ServiceArn
ServiceUrl
Status
```

### 7. Check service status

```bash
aws apprunner list-services --region "$AWS_REGION"
```

Wait until status becomes:

```text
RUNNING
```

### 8. Test deployed backend

Use the `ServiceUrl` from App Runner.

```bash
curl https://YOUR_APPRUNNER_SERVICE_URL/health
```

Expected:

```json
{
  "status": "ok"
}
```

### 9. Clean temp policy files

```bash
rm /tmp/apprunner-ecr-trust-policy.json
rm /tmp/apprunner-instance-trust-policy.json
rm /tmp/apprunner-instance-policy.json
```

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
[ ] AgentCore runtime points to the ECR image or App Runner service is running
[ ] Deployed /health works
[ ] Deployed /api/assistant/query works
```

## Network recommendation for dev

For the first dev deployment, avoid a custom VPC unless AgentCore requires it. The backend needs outbound internet access for Gemini, Alpha Vantage, and Yahoo/yfinance calls.

If a private VPC is used later, configure outbound internet access through NAT or another approved egress path.
