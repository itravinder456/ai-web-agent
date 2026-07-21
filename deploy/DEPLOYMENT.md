# AI Web Agent — ECS Fargate Deployment Guide

> Account IDs, the ALB DNS name, subnet/security-group IDs, and the IAM username in this
> document are placeholders — the real values have been redacted before publishing.

## Current Status

| Service          | Running | Desired | Target Group               | Health Check Path |
| ---------------- | ------- | ------- | -------------------------- | ----------------- |
| backend-service  | 1       | 1       | `ai-web-agent-backend-tg`  | `/docs`           |
| frontend-service | 1       | 1       | `ai-web-agent-frontend-tg` | `/`               |

**Live URL:** `http://ai-web-agent-alb-xxxxxxxxxx.ap-south-2.elb.amazonaws.com`

---

## Overview

This document describes the full process used to deploy the AI Web Agent to AWS ECS Fargate.
The application consists of two containers running in a single ECS cluster, served through
a single Application Load Balancer (ALB).

**Backend** (`FastAPI + LangGraph`) — an AI agent that answers questions by optionally
searching the web and scraping pages, then streaming the response via SSE.

**Frontend** (`Next.js 16 + React 19`) — a chat UI that connects to the backend's
`/api/ask-stream` SSE endpoint via the ALB.

### Architecture

```
Internet
    │
    ▼
ALB: ai-web-agent-alb  (port 80)
    ├── /api/*  ──► backend-service  (FastAPI, port 8000)
    └── /*      ──► frontend-service (Next.js,  port 3000)

ECS Cluster: ai-web-agent-cluster  [Fargate]
    ├── backend-service   → Task def: ai-web-agent-backend  (512 CPU / 1024 MB)
    └── frontend-service  → Task def: ai-web-agent-frontend (256 CPU /  512 MB)

ECR
    ├── ai-web-agent/backend   (python:3.12-slim)
    └── ai-web-agent/frontend  (node:20-alpine, multi-stage)

Secrets Manager
    └── ai-web-agent/dev-qs00ki  → JSON: { "GROQ_SECRET_KEY": "gsk_..." }

IAM
    ├── ai-agent              (task role  — app reads Secrets Manager at startup)
    └── ecsTaskExecutionRole  (exec role  — ECS pulls ECR image, writes CloudWatch logs)

Security Groups
    ├── ALB SG:      inbound TCP 80 from 0.0.0.0/0
    ├── backend-sg:  inbound TCP 8000 from ALB SG  (sg-0123456789abcdef0)
    └── frontend-sg: inbound TCP 3000 from ALB SG
```

**Key design decisions:**

- The ALB is the single entry point for both services. Path-based routing (`/api/*`) means
  the frontend calls `/api/ask-stream` on the same origin — no CORS headers required in prod.
- The backend **never** stores `GROQ_SECRET_KEY` in its image or task definition env vars.
  The key is fetched at startup from Secrets Manager using the `ai-agent` task role credentials
  that ECS injects automatically (no STS AssumeRole needed on ECS itself).
- The frontend image **bakes in** `NEXT_PUBLIC_BACKEND_URL` at Docker build time — Next.js
  compiles public env vars directly into the JS bundle, so they cannot be injected at runtime.
- ALB idle timeout is 300 s (default 60 s is too short for long SSE streams).

---

## Account & Region

| Item           | Value                                                                           |
| -------------- | ------------------------------------------------------------------------------- |
| AWS Account ID | `123456789012`                                                                  |
| Region         | `ap-south-2` (Asia Pacific — Hyderabad)                                         |
| ALB DNS        | `ai-web-agent-alb-xxxxxxxxxx.ap-south-2.elb.amazonaws.com`                      |
| ECS Cluster    | `ai-web-agent-cluster`                                                          |
| Backend ECR    | `123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend`            |
| Frontend ECR   | `123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend`           |
| Secret ARN     | `arn:aws:secretsmanager:ap-south-2:123456789012:secret:ai-web-agent/dev-qs00ki` |
| Task Role      | `arn:aws:iam::123456789012:role/ai-agent`                                       |
| Execution Role | `arn:aws:iam::123456789012:role/ecsTaskExecutionRole`                           |

---

## Prerequisites

- AWS CLI installed and configured (`aws configure`)
- Docker Desktop installed and running
- Permissions: the IAM user (`your-iam-user`) needs ECR push access
  (`AmazonEC2ContainerRegistryPowerUser` managed policy)

---

## Step 1 — Dockerfiles

**Why:** Containers need a reproducible build. Two separate Dockerfiles are used because
the backend (Python) and frontend (Node.js) have completely different runtimes.

### Backend (`ai-web-agent-backend/Dockerfile`)

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`requirements.txt` is copied and installed before the app code so Docker can cache
the dependency layer — rebuilds are fast unless dependencies change.

### Frontend (`ai-web-agent-frontend/Dockerfile`)

Multi-stage build — the builder stage compiles the Next.js app, the runner stage contains
only the output needed to serve it (much smaller final image).

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG NEXT_PUBLIC_BACKEND_URL
ENV NEXT_PUBLIC_BACKEND_URL=$NEXT_PUBLIC_BACKEND_URL
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
```

`next.config.ts` must have `output: "standalone"` for the standalone folder to be generated.

### .dockerignore files

Both services have `.dockerignore` to exclude files that must not enter the image:

- **Backend:** `.venv`, `__pycache__`, `.env` (secrets must never be in the image)
- **Frontend:** `node_modules`, `.next`, `.env*`

---

## Step 2 — ECR (Elastic Container Registry)

**Why:** ECS pulls container images from ECR at task startup. ECR is AWS's private
Docker registry — images stay within the AWS network, which is faster and more secure
than Docker Hub.

### Create repositories

Console: **ECR → Repositories → Create repository** (private)

| Repository              | Purpose       |
| ----------------------- | ------------- |
| `ai-web-agent/backend`  | FastAPI image |
| `ai-web-agent/frontend` | Next.js image |

### Log in and push

```powershell
# Log in (token is valid for 12 hours)
$pass = aws ecr get-login-password --region ap-south-2
docker login --username AWS --password $pass 123456789012.dkr.ecr.ap-south-2.amazonaws.com

# Build and push backend
cd ai-web-agent-backend
docker build -t 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend:latest .
docker push 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend:latest

# Build and push frontend (ALB DNS must be known first — see Step 4)
cd ../ai-web-agent-frontend
docker build `
  --build-arg NEXT_PUBLIC_BACKEND_URL=http://ai-web-agent-alb-xxxxxxxxxx.ap-south-2.elb.amazonaws.com `
  -t 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend:latest .
docker push 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend:latest
```

> **Note:** Use `aws ecr get-login-password` (AWS CLI), not `Get-ECRLoginCommand`
> (that requires the AWS Tools for PowerShell module which is separate).

---

## Step 3 — IAM Roles

**Why:** ECS uses two distinct IAM roles for different concerns.

### Role 1 — `ecsTaskExecutionRole` (infrastructure role)

**Used by:** AWS ECS control plane (not your code)  
**Does:** Pulls the Docker image from ECR + writes container logs to CloudWatch

Console: **IAM → Roles → Create role**

- Trusted entity: **AWS service → Elastic Container Service Task**
- Policy: `AmazonECSTaskExecutionRolePolicy` (AWS managed)
- Name: `ecsTaskExecutionRole`

### Role 2 — `ai-agent` (application role)

**Used by:** Your running container code  
**Does:** Calls AWS Secrets Manager to fetch `GROQ_API_KEY` at startup

This role already existed. Two things were configured:

1. **Trust policy** — allows ECS tasks to assume it:

```json
{
  "Effect": "Allow",
  "Principal": { "Service": "ecs-tasks.amazonaws.com" },
  "Action": "sts:AssumeRole"
}
```

2. **Permission policy** — allows reading the specific secret:

```json
{
  "Effect": "Allow",
  "Action": "secretsmanager:GetSecretValue",
  "Resource": "arn:aws:secretsmanager:ap-south-2:123456789012:secret:ai-web-agent/dev-qs00ki"
}
```

### ECS Service-Linked Role

ECS also requires a service-linked role (`AWSServiceRoleForECS`) created once per account.
This is not created manually — ECS creates it automatically the first time, but your IAM
user needs `iam:CreateServiceLinkedRole` permission, or you can create it via:

Console: **IAM → Roles → Create role → AWS service → Elastic Container Service**
(not "Task" — the top-level ECS option). AWS names it `AWSServiceRoleForECS` automatically.

---

## Step 4 — Application Load Balancer (ALB)

**Why:** A single public entry point for both frontend and backend. Path-based routing
(`/api/*` → backend, everything else → frontend) means the frontend can call
`/api/ask-stream` without CORS issues — both appear to be on the same origin.

### Create ALB

Console: **EC2 → Load Balancers → Create load balancer → Application Load Balancer**

| Setting         | Value                                                           |
| --------------- | --------------------------------------------------------------- |
| Name            | `ai-web-agent-alb`                                              |
| Scheme          | Internet-facing                                                 |
| IP address type | IPv4                                                            |
| VPC             | your VPC                                                        |
| Subnets         | 2 public subnets in different AZs (ALB requires at least 2 AZs) |
| Security group  | new SG: allow inbound TCP 80 from `0.0.0.0/0`                   |

### Set idle timeout for SSE streaming

**Why:** The backend uses Server-Sent Events (SSE) for streaming responses. The default
ALB idle timeout (60s) can cut off long responses. Setting it to 300s prevents this.

Console: ALB → **Attributes tab → Edit → Idle timeout = 300**

---

## Step 5 — Target Groups

**Why:** Target groups tell the ALB which containers to send traffic to, and define
health checks so the ALB only sends traffic to healthy containers.

Console: **EC2 → Target Groups → Create target group** (create two)

| Setting           | Backend TG                | Frontend TG                |
| ----------------- | ------------------------- | -------------------------- |
| Target type       | IP addresses              | IP addresses               |
| Name              | `ai-web-agent-backend-tg` | `ai-web-agent-frontend-tg` |
| Protocol / Port   | HTTP / 8000               | HTTP / 3000                |
| VPC               | your VPC                  | your VPC                   |
| Health check path | `/docs`                   | `/`                        |

> Target type must be **IP addresses** (not Instance) because Fargate tasks don't run on
> EC2 instances — ECS registers the task's private IP directly.

---

## Step 6 — ALB Listener Rules

**Why:** Rules define how the ALB routes incoming requests to the correct target group.

Console: ALB → **Listeners → port 80 → Manage rules**

| Priority | Condition         | Action                                |
| -------- | ----------------- | ------------------------------------- |
| 1        | Path is `/api/*`  | Forward to `ai-web-agent-backend-tg`  |
| Default  | (everything else) | Forward to `ai-web-agent-frontend-tg` |

---

## Step 7 — Security Groups for ECS Tasks

**Why:** ECS tasks run in your VPC and need inbound rules. Restricting to only the ALB
security group ensures no direct public access to containers — all traffic must go through
the load balancer.

Console: **EC2 → Security Groups → Create security group** (create two)

**`ai-web-agent-backend-sg`:**

- Inbound: TCP 8000, source = ALB security group ID

**`ai-web-agent-frontend-sg`:**

- Inbound: TCP 3000, source = ALB security group ID

---

## Step 8 — CloudWatch Log Groups

**Why:** Fargate containers have no persistent storage. Logs must be shipped to
CloudWatch or they are lost when a task stops.

Console: **CloudWatch → Log groups → Create log group**

| Log Group                    | Streams                                       |
| ---------------------------- | --------------------------------------------- |
| `/ecs/ai-web-agent/backend`  | One stream per task run, prefixed `backend/`  |
| `/ecs/ai-web-agent/frontend` | One stream per task run, prefixed `frontend/` |

Region: `ap-south-2`

---

## Step 9 — ECS Cluster

**Why:** The cluster is a logical boundary that groups your ECS services and tasks.
Fargate clusters have no EC2 instances to manage — AWS handles the underlying compute.

Console: **ECS → Clusters → Create cluster**

| Setting        | Value                  |
| -------------- | ---------------------- |
| Name           | `ai-web-agent-cluster` |
| Infrastructure | AWS Fargate            |

> **Common error:** `Unable to assume the service linked role` — means `AWSServiceRoleForECS`
> doesn't exist yet. Create it via IAM first (see Step 3).

---

## Step 10 — Task Definitions

**Why:** A task definition is the blueprint for a container — it specifies the image,
CPU/memory, ports, environment variables, IAM roles, and log configuration.

Console: **ECS → Task definitions → Create new task definition → Create with JSON**

### Backend (`deploy/backend-task-def.json`)

```json
{
  "family": "ai-web-agent-backend",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "512",
  "memory": "1024",
  "taskRoleArn": "arn:aws:iam::123456789012:role/ai-agent",
  "executionRoleArn": "arn:aws:iam::123456789012:role/ecsTaskExecutionRole",
  "containerDefinitions": [
    {
      "name": "backend",
      "image": "123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend:latest",
      "portMappings": [{ "containerPort": 8000, "protocol": "tcp" }],
      "environment": [
        {
          "name": "AWS_SECRET_NAME",
          "value": "arn:aws:secretsmanager:ap-south-2:123456789012:secret:ai-web-agent/dev-qs00ki"
        },
        { "name": "AWS_REGION", "value": "ap-south-2" },
        { "name": "GROQ_MODEL", "value": "llama-3.1-8b-instant" }
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/ai-web-agent/backend",
          "awslogs-region": "ap-south-2",
          "awslogs-stream-prefix": "backend"
        }
      },
      "essential": true
    }
  ]
}
```

**Key points:**

- `taskRoleArn` = `ai-agent` — used by FastAPI code to call Secrets Manager at startup
- `executionRoleArn` = `ecsTaskExecutionRole` — used by ECS control plane to pull the image and write logs
- `GROQ_SECRET_KEY` is **NOT** in environment — it is fetched from Secrets Manager at startup
- `GROQ_MODEL` is in environment (safe — not a secret)
- `AWS_ROLE_ARN` is **NOT** in environment — on ECS the task IS the IAM role; adding it would cause STS AssumeRole to fail (role chaining is disallowed unless explicitly permitted)

### Frontend (`deploy/frontend-task-def.json`)

```json
{
  "family": "ai-web-agent-frontend",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "256",
  "memory": "512",
  "executionRoleArn": "arn:aws:iam::123456789012:role/ecsTaskExecutionRole",
  "containerDefinitions": [
    {
      "name": "frontend",
      "image": "123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend:latest",
      "portMappings": [{ "containerPort": 3000, "protocol": "tcp" }],
      "environment": [{ "name": "NODE_ENV", "value": "production" }],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/ai-web-agent/frontend",
          "awslogs-region": "ap-south-2",
          "awslogs-stream-prefix": "frontend"
        }
      },
      "essential": true
    }
  ]
}
```

**Key points:**

- No `taskRoleArn` — frontend needs no AWS API access
- `NEXT_PUBLIC_BACKEND_URL` is NOT here — it was baked into the image at build time
- Lower CPU/memory than backend since Next.js in production is mostly serving static files

---

## Step 11 — ECS Services

**Why:** A service keeps the desired number of tasks running at all times and integrates
with the ALB to register/deregister task IPs as targets automatically.

Console: **ECS → Clusters → ai-web-agent-cluster → Services → Create** (do twice)

### Backend Service

| Setting                   | Value                                    |
| ------------------------- | ---------------------------------------- |
| Launch type               | Fargate                                  |
| Task definition           | `ai-web-agent-backend` (latest revision) |
| Service name              | `backend-service`                        |
| Desired tasks             | `1`                                      |
| VPC                       | your VPC                                 |
| Subnets                   | your public subnet(s)                    |
| Security group            | `ai-web-agent-backend-sg`                |
| Public IP                 | Enabled                                  |
| Load balancer             | `ai-web-agent-alb`                       |
| Container to load balance | `backend : 8000`                         |
| Target group              | `ai-web-agent-backend-tg` (existing)     |

### Frontend Service

Same as above, with:

- Task definition: `ai-web-agent-frontend`
- Service name: `frontend-service`
- Security group: `ai-web-agent-frontend-sg`
- Container: `frontend : 3000`
- Target group: `ai-web-agent-frontend-tg`

---

## Verification

1. ECS Console → Cluster → Services → wait for **Running: 1** on both services
2. Open `http://ai-web-agent-alb-xxxxxxxxxx.ap-south-2.elb.amazonaws.com` — Next.js UI loads
3. Ask a question — the browser calls `/api/ask-stream`, ALB routes it to FastAPI, response streams back

To check logs if something fails:
**CloudWatch → Log groups → `/ecs/ai-web-agent/backend`** → open the latest log stream

---

## Redeployment (updating the app)

When you make code changes:

```powershell
# Log in to ECR first (token expires every 12 hours)
$pass = aws ecr get-login-password --region ap-south-2
docker login --username AWS --password $pass 123456789012.dkr.ecr.ap-south-2.amazonaws.com

# ── Backend change ────────────────────────────────────────────────────────────
docker build --no-cache `
  -t 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend:latest `
  ./ai-web-agent-backend
docker push 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/backend:latest
aws ecs update-service --cluster ai-web-agent-cluster --service backend-service --force-new-deployment --region ap-south-2

# ── Frontend change ───────────────────────────────────────────────────────────
docker build --no-cache `
  --build-arg NEXT_PUBLIC_BACKEND_URL=http://ai-web-agent-alb-xxxxxxxxxx.ap-south-2.elb.amazonaws.com `
  -t 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend:latest `
  ./ai-web-agent-frontend
docker push 123456789012.dkr.ecr.ap-south-2.amazonaws.com/ai-web-agent/frontend:latest
aws ecs update-service --cluster ai-web-agent-cluster --service frontend-service --force-new-deployment --region ap-south-2
```

**Why `--no-cache`:** Docker can cache intermediate layers aggressively. If source files
are changed but Docker decides the `COPY` layer didn't change (e.g. because timestamps
match), the old compiled output goes into the image without your changes. `--no-cache`
forces a full rebuild every time — slower but always correct.

**Why `--force-new-deployment`:** ECS compares the task definition revision — not the image
content. Since the tag `latest` never changes in the task definition, ECS would not
otherwise pull the new image. This flag forces a rolling replacement.

### Updating env vars only (no code change)

Use the helper script `deploy/update-env.ps1`:

```powershell
# Edit deploy/backend-task-def.json or deploy/frontend-task-def.json first, then:
.\deploy\update-env.ps1 backend   # registers new task def revision and updates service
.\deploy\update-env.ps1 frontend
.\deploy\update-env.ps1 both
```

---

## Understanding ECS Service States

### `running: 2, desired: 1` — Is this a problem?

**No — this is normal during a rolling update.** ECS never kills the old task until the new
one passes health checks. The sequence is:

```
1. update-service called (or new deploy triggered)
2. ECS starts a NEW task (running goes from 1 → 2)
3. New task registers in the target group
4. ALB runs health checks on the new task
5. Once new task is healthy → old task is deregistered and stopped (running goes 2 → 1)
```

If it stays at `running: 2` for more than 5 minutes, the new task is failing health checks.

### How to diagnose a stuck/cycling task

**Step 1 — Check service events:**

```powershell
aws ecs describe-services --cluster ai-web-agent-cluster --services frontend-service backend-service --region ap-south-2 --query "services[*].{name:serviceName,running:runningCount,desired:desiredCount,events:events[0:5]}" --output json
```

Look for messages like `replaced N tasks due to an unhealthy status` — this means health
checks are repeatedly failing and ECS keeps cycling tasks.

**Step 2 — Get the stopped task's exit reason:**

```powershell
aws ecs list-tasks --cluster ai-web-agent-cluster --service-name frontend-service --desired-status STOPPED --region ap-south-2 --query "taskArns[0]" --output text
# Then describe it:
aws ecs describe-tasks --cluster ai-web-agent-cluster --tasks <TASK-ARN> --region ap-south-2 --query "tasks[0].containers[*].{name:name,reason:reason,exitCode:exitCode}" --output json
```

**Step 3 — Read CloudWatch logs** (fastest way to see what crashed):

Console: **CloudWatch → Log groups → `/ecs/ai-web-agent/backend` or `/ecs/ai-web-agent/frontend`**
→ open the latest log stream

---

## Lessons Learned During This Deployment

These are real problems that were hit and fixed. Each explains the root cause so you
recognise it faster next time.

### 1 — AZ mismatch between ECS subnets and ALB subnets

**Symptom:** Tasks registered in the target group but ALB health checks kept failing.

**Root cause:** The ECS services were configured with subnet `subnet-0123456789abcdef0`
(ap-south-2c), but the ALB was only across ap-south-2a and ap-south-2b. The ALB can only
route to targets in the same AZ as its own nodes — targets in ap-south-2c were unreachable.

**Fix:** Removed ap-south-2c from the subnet list of both ECS services. Only use subnets
whose AZs are covered by the ALB.

**Lesson:** Always make sure every subnet you put ECS tasks into is also registered in the ALB.
You can check the ALB's AZs in the EC2 → Load Balancers → Availability zones tab.

---

### 2 — Backend security group did not allow traffic from the ALB

**Symptom:** `503 Service Temporarily Unavailable` for all `/api/*` requests.

**Root cause:** The backend security group was created with a self-referencing inbound rule
(source = same SG), not a rule allowing the ALB security group. The ALB's health check
probes and request traffic were blocked at the VPC network layer before reaching the container.

**Fix:** Added an inbound TCP 8000 rule to the backend SG with source = ALB SG
(`sg-0123456789abcdef0`).

```powershell
aws ec2 authorize-security-group-ingress `
  --group-id <backend-sg-id> `
  --protocol tcp `
  --port 8000 `
  --source-group sg-0123456789abcdef0 `
  --region ap-south-2
```

**Lesson:** Container security groups must explicitly allow the ALB security group as source,
not just self-references or `0.0.0.0/0`.

---

### 3 — Backend container crashed on startup (STS AssumeRole failure on ECS)

**Symptom:** Backend task started then immediately exited with code 1. CloudWatch log showed
`AccessDenied` calling `sts:AssumeRole`.

**Root cause:** `AWS_ROLE_ARN` was included in the backend task definition environment
variables (copied from the local dev setup). On ECS, the task **already is** the IAM role —
credentials are injected via the ECS metadata endpoint. Calling `sts:AssumeRole` to assume
the same role you already are is disallowed (role chaining requires explicit `sts:AssumeRole`
permission on the role itself, which was not configured for self-assumption).

**Fix (two parts):**

1. In `app/config.py`, changed `_load_from_aws()` to skip `AssumeRole` entirely when
   `AWS_ROLE_ARN` is not set, and use boto3 default credentials instead:

```python
role_arn = os.getenv("AWS_ROLE_ARN")
if role_arn:
    client = assumed_role_client("secretsmanager")   # local dev: assume role explicitly
else:
    client = boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION", "ap-south-2"))  # ECS: task role is injected
```

2. Removed `AWS_ROLE_ARN` from `deploy/backend-task-def.json` entirely. Registered a new
   task definition revision (:2) and updated the service.

**Lesson:** On ECS Fargate, never pass `AWS_ROLE_ARN` as an env var — it makes the app try
to assume a role it already is. The `AWS_ROLE_ARN` pattern is for **local dev** only, where
there are no injected credentials and the developer's IAM user needs to assume the task role.

---

### 4 — Stale Docker build cache — code changes not compiled in

**Symptom:** The deployed container was running the old version of the code even after rebuild.

**Root cause:** When `docker build` is run without `--no-cache`, Docker reuses cached layers.
If the file timestamps didn't change (e.g. after a `git pull` or copy without modifying),
Docker skips the `COPY` and everything after it — the old code stays in the image.

**Fix:** Always rebuild with `--no-cache`:

```powershell
docker build --no-cache -t <image-tag> .
```

**Lesson:** For production rebuilds, always use `--no-cache`. The build is a few minutes
slower but guarantees freshness. Cache is only safe for initial development iteration.

---

### 5 — ECS service-linked role didn't exist

**Symptom:** Clicking "Create service" in ECS console showed error:
`Unable to assume the service linked role`

**Root cause:** `AWSServiceRoleForECS` is created once per account and was never created
in this AWS account before.

**Fix:** Created via **IAM → Roles → Create role → AWS service → Elastic Container Service**
(not "ECS Task" — the top-level "Elastic Container Service" option). AWS names it
`AWSServiceRoleForECS` automatically.

---

## Common Errors & Fixes

| Error                                                 | Cause                                                                       | Fix                                                                                                                             |
| ----------------------------------------------------- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `Unable to assume service linked role`                | `AWSServiceRoleForECS` doesn't exist in this account                        | Create via IAM Console → Roles → AWS service → ECS (not Task) — see Lessons Learned #5                                          |
| `AccessDeniedException` on Secrets Manager at startup | `ai-agent` role missing `secretsmanager:GetSecretValue`                     | Attach inline policy to `ai-agent` role                                                                                         |
| `AccessDenied` calling `sts:AssumeRole` at startup    | `AWS_ROLE_ARN` set in task def; ECS tried to assume the role it already has | Remove `AWS_ROLE_ARN` from task def env vars — see Lessons Learned #3                                                           |
| `Get-ECRLoginCommand not recognized`                  | AWS Tools for PowerShell not installed                                      | Use `aws ecr get-login-password` (AWS CLI) instead                                                                              |
| `ecr:GetAuthorizationToken` AccessDenied              | IAM user missing ECR permission                                             | Attach `AmazonEC2ContainerRegistryPowerUser` to the IAM user                                                                    |
| Docker daemon not running                             | Docker Desktop not started                                                  | Start Docker Desktop, wait for tray icon to be ready                                                                            |
| `unknown flag: --cluster` in docker push              | Two commands got merged into one line                                       | Run `docker push` and `aws ecs update-service` as separate commands                                                             |
| `CannotPullContainerError: ... not found`             | Image was never pushed to ECR (push failed silently earlier)                | Re-run `docker push` then `aws ecs update-service --force-new-deployment`                                                       |
| Frontend shows wrong backend URL                      | `NEXT_PUBLIC_BACKEND_URL` baked in wrong value at build time                | Rebuild image with correct `--build-arg` and redeploy                                                                           |
| Code changes not in deployed container                | Docker layer cache reused old `COPY` layer                                  | Rebuild with `--no-cache` — see Lessons Learned #4                                                                              |
| Tasks stuck in PROVISIONING                           | Execution role can't pull ECR image                                         | Verify `ecsTaskExecutionRole` has `AmazonECSTaskExecutionRolePolicy`                                                            |
| ALB returns 503 for all requests                      | Container SG only has self-reference inbound, not ALB SG                    | Add inbound rule: TCP on container port, source = ALB security group ID — see Lessons Learned #2                                |
| Tasks pass health check but ALB still 503             | ECS tasks are in a subnet not covered by the ALB (AZ mismatch)              | Only use subnets whose AZs match the ALB's registered AZs — see Lessons Learned #1                                              |
| Tasks cycling (unhealthy) — app crash                 | Container exits on startup (bad config, missing env var)                    | Check CloudWatch logs for the stopped task                                                                                      |
| Tasks cycling (unhealthy) — health check timeout      | ALB health check fails (app slow to start, wrong port, wrong path)          | Increase health check grace period on the ECS service, or relax ALB health check thresholds (healthy threshold=2, interval=30s) |
| `running: 2, desired: 1` for >5 min                   | New task failing health checks — ECS keeps cycling                          | Check Step 2 below (stopped task reason) and CloudWatch logs                                                                    |

---

## Health Check Tuning

If tasks cycle because the app takes a few seconds to start, adjust the ALB target group
health check settings:

Console: **EC2 → Target Groups → select TG → Health checks tab → Edit**

| Setting             | Recommended value | Why                                                     |
| ------------------- | ----------------- | ------------------------------------------------------- |
| Healthy threshold   | 2                 | Only needs 2 consecutive successes to be marked healthy |
| Unhealthy threshold | 3                 | Allows 3 failures before marking unhealthy (default)    |
| Timeout             | 10s               | Give the app time to respond                            |
| Interval            | 30s               | Check every 30s (not too aggressive)                    |

And on the ECS service, set a **health check grace period** so new tasks aren't killed
before the app has time to start:

Console: ECS → Service → Update → **Health check grace period = 60** (seconds)
