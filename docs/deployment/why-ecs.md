# ADR 002: WHY ECS ON FARGATE ?

## Status

Accepted

## Context

Ledgerline runs as a set of containerized services: an API, background workers, and supporting pieces such as Redis. The hosting platform has already been decided: the services run on AWS, for the reasons given in the ADR, [Why AWS](why-aws.md). This decision is about the orchestrator only: what schedules, runs and replaces those containers inside AWS.

Three options were considered: EKS, ECS on EC2, and ECS on Fargate. The team is small and does not have people to dedicate to running a cluster, and the system operates in a regulated setting, so every layer of the platform that has to be patched, hardened and evidenced to an auditor counts as a cost. The choice is therefore judged on operational burden and security surface, not on raw compute price.



## Why ECS on Fargate, and not EKS or ECS on EC2

| Dimension | ECS on Fargate (chosen) | EKS | ECS on EC2 |
| --- | --- | --- | --- |
| Orchestration fee | None. Compute is billed per task (a running container) | $0.10 per hour ($73 a month), rising to $0.60 per hour ($438 a month) once a Kubernetes version reaches extended support | None. Compute is billed per whole instance, used or not |
| Compute, 4 vCPU / 16 GB, running 24/7 | About $170 a month | Same compute as ECS on EC2 or Fargate, plus the $73 a month fee | About $147 a month (m7i.xlarge), if the instance is fully packed |
| Version upgrades | Nothing to upgrade. AWS runs the platform | A new Kubernetes minor version about every four months. 14 months of standard support, then 12 months of extended support at six times the price | AMI and agent updates |
| Operational effort | One vendor estimate: 2 to 5 engineer-hours a month for a ten-person team | Same estimate: 20 to 60 hours a month for a self-run stack with GitOps, autoscaling and observability | Host patching on top |
| Security surface to configure | Task definitions, IAM roles, security groups | All of that plus RBAC, network policies, admission control, cluster endpoint access, node hardening and add-ons | All of ECS plus host hardening |
| Isolation | Each task in its own isolated environment | Per pod on Fargate profiles, shared nodes otherwise | Tasks share the host kernel |
| Portability | Orchestration config is AWS-specific. Container images are not | Portable Kubernetes | AWS-specific |
| Audit evidence | Fewest moving parts to evidence | Cluster, add-ons and nodes each need evidence | Every host needs patch evidence |

The orchestration fee is not the real difference. $73 a month is noise next to engineering time. Operations decide it. The real difference is the operational burden, and the security surface to configure. Fargate is a managed service, so AWS runs the platform and handles patching. EKS and ECS on EC2 both require patching and hardening of the underlying hosts, which adds risk and work.

Also, despite Kubernetes being the "industry standard" and ECS being an AWS-only service, the lock-in lives in the orchestration config (task definitions and services), not in the container images. Moving to EKS later means rewriting deployment definitions, not rebuilding applications.


### Why not EKS ?
EKS would have been the right answer if Ledgerline needed Kubernetes-only tooling, i.e. a multi-cloud setup or a platform team large enough to own a cluster. None of those apply today.

ECS on EC2 is cheaper per task (~30 to 40% below Fargate at raw prices, and up to about 3x cheaper with perfect packing), but brings host patching, AMI management and a shared kernel between tasks.

For a small team in a regulated setting, Fargate is worth the premium.



## How the setup improves security

Each layer closes off a different route. Together they leave very little that is directly exposed.

| Layer | Control | What it stops or limits |
| --- | --- | --- |
| Edge | The ALB is the only internet entry. TLS ends there with a managed certificate. Invalid HTTP headers are dropped | Direct hits on services, interception, header-based request attacks |
| Network | Public and private services in separate subnets. No public IPs on tasks. VPC endpoints for ECR, S3 and CloudWatch Logs, so image pulls and log traffic never touch the internet. Task security groups accept traffic only from the ALB (to confirm) | Scanning, lateral reach from the internet, direct access to Redis and workers, data leaving over the internet |
| Compute | Fargate: per-task isolation, no host to log into or patch, deploys replace tasks instead of patching them in place | Host compromise, kernel sharing between tasks, configuration drift |
| Identity | Separate execution and task roles, one pair per service, scoped down. Task roles issue temporary credentials. No static keys in containers. No registry credentials, since ECR pulls use the execution role | Credential theft, over-privileged containers, wide blast radius |
| Secrets | Secrets Manager references instead of environment variables (to confirm) | Secrets leaking through task definitions, logs and process listings |
| Detection | Container Insights metrics on the cluster, ALB access logs, ECS Exec recorded in CloudTrail, Security Hub and Config checks. Container logs in CloudWatch to follow | Silent compromise and configuration drift |



## Compliance

### Enforcing the patterns automatically

Security Hub CSPM and AWS Config ship checks for ECS, load balancers and ECR that flag drift. A setting that is right today can be changed tomorrow, and these catch it. The ones that matter here:

| Service | Security Hub check | Status here |
| --- | --- | --- |
| ECS | Services do not auto-assign public IPs | Met by design |
| ECS | Containers have a read-only root filesystem | In Progress |
| ECS | Secrets are not passed as environment variables | In Progress |
| ECS | Task definitions have a logging configuration | Not yet, container logging is scheduled |
| ECS | Clusters use Container Insights | Met |
| ELB | HTTP listeners redirect to HTTPS | Met |
| ELB | ALB drops invalid HTTP headers | Met |
| ELB | ALB access logging enabled | In Progress |
| ELB | ALB deletion protection enabled | In Progress |
| ELB | ALB spans multiple AZs | Not met in dev (expected), required in production |
| ECR | Image scanning, tag immutability, lifecycle policy | Met |


### Gaps to close
- **Plain HTTP inside the VPC.** SSL ends at the ALB, so traffic from the ALB to tasks, and between services, is unencrypted. NIST SC-8 and PCI 4.2.1 point at transmission security. Whether internal traffic needs encrypting depends on what data crosses it. If it carries regulated data, the ALB can re-encrypt to the targets and Redis can use TLS. If not, write the decision down as an accepted risk.
- **Log retention.** PCI 10.5.1 wants at least 12 months of audit logs, with three months immediately available. Set CloudWatch retention to match on the Container Insights log group and the future container log groups, and write ALB access logs to S3 (ELB.5). KMS encryption on those log groups is a manual step. Logs can hold personal data, so GDPR retention applies too.
- **WAF.** AWS WAF can sit in front of the ALB for managed rule sets and rate limiting. Worth adding for an internet-facing financial API.
- **Stateful services.** Fargate storage is temporary and disappears with the task. Redis as a cache is fine. Anything that must survive a restart needs EFS or a managed service. This includes a message broker, if one runs as a container.
- **Region (GDPR Chapter V).** Pick the region with data residency in mind.
