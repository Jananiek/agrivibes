# AgriVibe AWS deployment guide

This guide describes the AWS ECS Fargate deployment for AgriVibe: its container layout, AWS prerequisites, secrets, GitHub Actions setup, deployment steps, and checks after release. The workflow deploys to existing AWS resources; it does not provision the VPC, ALB, ECS cluster, roles, or services.

## 1. Architecture

```mermaid
flowchart LR
    Browser --> ALB
    ALB -->|frontend routes, port 7860| Frontend
    Frontend -->|AGRIVIBE_API| Backend
    subgraph frontend_svc[Frontend ECS service]
        Frontend[Gradio frontend]
    end
    subgraph backend_svc[Backend ECS service: one shared task]
        Backend[FastAPI backend]
        Backend -->|127.0.0.1:8001/mcp| FieldSat[FieldSat MCP]
        Backend -->|127.0.0.1:8002/mcp| Market[Market MCP]
    end
    Backend --> OpenAI
    Backend --> Pinecone
    FieldSat --> Copernicus
    FieldSat --> OpenMeteo[Open-Meteo]
    Backend --> Langfuse
```

There are two ECS services. The frontend service has one `frontend` container. The backend service has one task with three containers named `backend`, `fieldsat`, and `market-mcp`. They share the task's `awsvpc` network, which lets the backend reach the MCP containers on loopback. Keep ports `8001` and `8002` private; only the backend's port `8000` needs an ALB target group.

The workflow builds four image variants but uses **two ECR repositories**:

Image | ECR repository and tag |
|---|---|
| Backend | `agrivibes/backend:backend-<commit-sha>` |
| FieldSat MCP | `agrivibes/backend:fieldsat-<commit-sha>` |
| Market MCP | `agrivibes/backend:market-mcp-<commit-sha>` |
| Frontend | `agrivibes/frontend:<commit-sha>` |

## 2. AWS networking and traffic flow

This deployment uses **public subnets without a NAT gateway**. Put the ALB and ECS tasks in public subnets, enable auto-assign public IP for both ECS services, and route `0.0.0.0/0` from those subnets to an Internet Gateway. This gives tasks outbound access to AWS and external services. Security groups still control inbound access; a public IP does not by itself make a container port reachable.

### How requests travel

| Step | Connection | What happens |
|---|---|---|
| 1 | Client → ALB on `80`/`443` | The ALB is the public entry point. Redirect HTTP to HTTPS for a public deployment. |
| 2 | ALB → ECS target group | API paths go to backend port `8000`. The default route goes to frontend port `7860`. |
| 3 | Frontend → backend | The Gradio server calls the URL in `AGRIVIBE_API`. It can use the ALB URL (API path rules apply) or an internal ECS service-discovery URL. |
| 4 | Backend → MCP containers | Backend calls `127.0.0.1:8001/mcp` and `127.0.0.1:8002/mcp` inside its shared ECS task. This traffic does not pass through the ALB. |
| 5 | ECS tasks → AWS/external services | Tasks make outbound HTTPS calls to ECR, CloudWatch, SSM/Secrets Manager, OpenAI, Pinecone, Copernicus, Open-Meteo, and optionally Langfuse. |

Configure the ALB listener with path rules sending `/ask`, `/chat`, `/documents`, `/search`, `/threads*`, `/feedback`, `/health`, `/docs*`, `/openapi.json`, and `/redoc` to the backend target group. Set the frontend target group as the default route so Gradio root, assets, and other UI paths go to the frontend. A rule matching only `/` will not cover Gradio asset paths.

### Security groups

Use separate security groups for the ALB, frontend tasks, and backend tasks. Security groups are stateful, so response traffic for an allowed connection is automatically allowed.

| Security group | Direction | Port | Allowed peer | Purpose |
|---|---|---:|---|---|
| ALB | Inbound | `80`, `443` | Intended client networks; `0.0.0.0/0` for a public demo | Accept web requests; redirect `80` to `443` when HTTPS is configured. |
| ALB | Outbound | `7860`, `8000` | Frontend-task SG and backend-task SG | Forward traffic to ECS targets. |
| Frontend tasks | Inbound | `7860` | ALB SG only | Let the ALB reach Gradio. |
| Backend task | Inbound | `8000` | ALB SG only when `AGRIVIBE_API` uses the ALB | Let the ALB reach FastAPI. |
| Backend task | Inbound | `8000` | Frontend-task SG only when `AGRIVIBE_API` uses direct ECS service discovery | Let frontend-to-backend calls bypass the ALB. |
| Frontend/backend tasks | Outbound | `443` | Required AWS and external endpoints | Pull images, write logs, read secrets, and call application providers. |

Do not allow public inbound access directly to ECS task ports `7860` or `8000`; allow them only from the ALB SG (or from the frontend SG for direct internal backend calls). Do not create public ALB target groups or inbound rules for MCP ports `8001` and `8002`.

### AWS resources to create once

Use one AWS region for ECR, ECS, and the GitHub Actions role. The workflow builds `linux/arm64`; ECS must use Linux ARM64 Fargate or compatible Graviton capacity.

1. **VPC:** public subnets in at least two Availability Zones, an Internet Gateway, and a default route to that gateway. Enable auto-assign public IP in the network configuration for both ECS services.
2. **ECR:** repositories `agrivibes/backend` and `agrivibes/frontend`.
3. **ECS:** cluster, backend task definition and service, and frontend task definition and service, using `awsvpc` networking. Start with one task per service. The backend uses one Uvicorn worker and in-memory conversation state; multiple backend tasks can send a later request to a task that does not have that conversation.
4. **ALB:** internet-facing ALB, listener(s), and IP target groups for frontend port `7860` and backend port `8000`. Configure the listener rules described above.
5. **Logs and health checks:** configure CloudWatch logs for each container. Check backend `GET /health` on port `8000` and frontend `GET /` on port `7860`. FieldSat and Market MCP images include TCP container health checks on ports `8001` and `8002`.
6. **IAM roles:** configure an ECS task execution role to pull ECR images, write container logs, and read task secrets. The task role is separate; grant it permissions only when the application needs AWS API access at runtime.

### Backend task definition

Create three containers with these exact names; the deployment workflow selects them by name:

| Container name | Port | Health check |
|---|---:|---|
| `backend` | `8000` | `GET /health` |
| `fieldsat` | `8001` | TCP connection |
| `market-mcp` | `8002` | TCP connection |

Set these environment variables on `backend`:

```text
FIELDSAT_URL=http://127.0.0.1:8001/mcp
MARKET_MCP_URL=http://127.0.0.1:8002/mcp
LANGFUSE_ENVIRONMENT=production
```

Set credentials through the ECS container `secrets` configuration, not as plaintext environment values:

| Container | Required or optional secret | Purpose |
|---|---|---|
| `backend` | `OPENAI_API_KEY` (required) | Model and moderation calls |
| `backend` | `PINECONE_API_KEY` (required) | Vector search and reranking |
| `backend` | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (optional) | Tracing |
| `fieldsat` | `COPERNICUS_CLIENT_ID`, `COPERNICUS_CLIENT_SECRET` (optional for live satellite data) | Copernicus Data Space access |

Store these in SSM Parameter Store as SecureString or in Secrets Manager. Give the ECS task execution role read access to the selected secret ARNs. If a customer-managed KMS key encrypts SSM parameters, grant the execution role `kms:Decrypt` for that key. Open-Meteo does not require a credential. Market MCP reads its CSV bundled in the image.

### Frontend task definition

Use one container named exactly `frontend` on port `7860`.  The frontend makes backend requests from its server process. 

## 3. Configure GitHub Actions access

The deploy job uses GitHub OIDC, not long-lived AWS access keys.

1. In AWS IAM, configure the GitHub OIDC identity provider with issuer `token.actions.githubusercontent.com` and audience `sts.amazonaws.com`.
2. Create a deployment role whose trust policy is limited to this repository's GitHub Environment `course`. Its subject should be:

   ```text
   repo:<OWNER>/<REPOSITORY>:environment:course
   ```

3. Grant only the workflow's required actions: ECR login and image push for the two repositories; ECS task-definition describe/register and service update; and `iam:PassRole` restricted to the ECS task roles used by these definitions.
4. In **GitHub repository Settings → Environments → course → Environment variables**, set:

   | Variable | Value |
   |---|---|
   | `AWS_ROLE_ARN` | ARN of the GitHub OIDC deployment role |
   | `AWS_REGION` | Region containing ECR and ECS, such as `ap-southeast-1` |
   | `ECS_CLUSTER` | ECS cluster name |
   | `BACKEND_TASK_FAMILY` | Backend task definition family |
   | `BACKEND_ECS_SERVICE` | Backend ECS service name |
   | `FRONTEND_TASK_FAMILY` | Frontend task definition family |
   | `FRONTEND_ECS_SERVICE` | Frontend ECS service name |

The names must match the resources created in AWS. Application credentials go in ECS secrets, not GitHub variables.

## 4. Deploy a change

1. Confirm both task definitions include the container names, ports, environment, secrets, and health checks above.
2. Confirm the ALB target groups and ECS services are healthy, and confirm the GitHub `course` environment variables are set.
3. Add `main` branch as rule in `course` environment's  Deployment branches and tags.This limits which branches and tags can deploy to this environment based on rules or naming patterns.
3. Push a commit to `main`, or manually run **Actions → Deploy → Run workflow**.
4. The workflow runs lint and tests for backend, FieldSat, Market MCP, and frontend. If they pass, it builds the ARM64 images, pushes them to ECR, writes the image digests into the task definitions, deploys both ECS services, and waits for stability.

The workflow updates existing task definitions and services; it does not create the cluster, ALB, target groups, task roles, or service networking.

## 5. Verify or troubleshoot

- Confirm the GitHub Actions `Deploy` run succeeded and both ECS services are stable.
- Open the ALB frontend URL and start a chat.
- Check backend `GET <backend URL>/health` returns `{"status":"ok"}`.
- Inspect ECS stopped-task reasons and CloudWatch logs if a container fails its health check.
- In the backend code, startup fails if FieldSat cannot be reached during MCP initialization.  Compose separately waits for both MCP containers to become healthy before starting the backend. In ECS, whether an MCP container failure also stops or replaces the task depends on the task definition's container settings.

## 6. Roll back

In ECS, update the affected service to the previous task definition revision and start a new deployment. That revision references the previous image digests. Or revert the source commit and deploy the revert through GitHub Actions. Keep the prior ECR images and task definition revisions until the release is verified.

## References

- [Deployment workflow](../.github/workflows/deploy.yml)
- [Backend environment example](../backend/.env.example)
- [FieldSat environment example](../fieldsat/.env.example)
- [Frontend environment example](../frontend/.env.example)
