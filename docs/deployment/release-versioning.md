# Release and Versioning Guide

Finance Analyst Assistant should use one version number consistently across Git, Python metadata, Docker image tags, and AgentCore runtime releases.

## Current baseline

The first workable backend baseline is:

```text
v0.1.0
```

The Python package version is currently set in:

```text
server/pyproject.toml
```

```toml
version = "0.1.0"
```

## Versioning style

Use semantic versioning:

```text
MAJOR.MINOR.PATCH
```

Meaning:

| Type | Example | Use when |
|---|---|---|
| PATCH | `v0.1.1` | Bug fix or deployment fix, no API/contract change |
| MINOR | `v0.2.0` | New compatible capability, new agent, new endpoint, or deployment milestone |
| MAJOR | `v1.0.0` | Breaking API/schema/runtime contract change |

## Recommended early versions

```text
v0.1.0 = first workable local baseline
v0.1.1 = Docker/AgentCore packaging fix if needed
v0.2.0 = first confirmed AWS AgentCore dev deployment
v1.0.0 = production-ready stable release
```

## Git release flow

Check status:

```bash
git status
```

Commit the working baseline:

```bash
git add .
git commit -m "Release finance analyst assistant baseline"
```

Create a version tag:

```bash
git tag v0.1.0
```

Push code and tags:

```bash
git push origin main
git push origin v0.1.0
```

## Docker image tags

Use immutable version tags and moving environment tags.

Immutable version tag:

```text
465273937288.dkr.ecr.us-west-2.amazonaws.com/finance-analyst-assistant:v0.1.0
```

Moving dev tag:

```text
465273937288.dkr.ecr.us-west-2.amazonaws.com/finance-analyst-assistant:dev
```

Rule:

```text
Use immutable version tags for releases.
Use dev/staging/prod tags only as convenient aliases.
Do not rely on latest for deployment.
```

## AgentCore runtime versioning

If AgentCore supports runtime versions or aliases, use this pattern:

```text
runtime: finance-analyst-assistant-dev
version: v0.1.0
alias: dev
image: ECR image tagged v0.1.0
```

Promotion should reuse the same image digest instead of rebuilding different images for the same version.

## Rollback rule

If a new deployment breaks:

```text
Point the runtime/alias back to the previous known-good image tag or digest.
```

Example:

```text
Current bad version: v0.1.1
Rollback target:     v0.1.0
```

## What must not be versioned in Git

Never commit:

```text
.env
.env.*
app-env.dev.secret.json
AWS access keys
Gemini API key
Alpha Vantage API key
```

Store deployed runtime secrets in AWS Secrets Manager.
