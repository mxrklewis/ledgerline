# ADR 001: WHY AWS ?

## Status

Accepted

## Context

Ledgerline is a financial system built from containerized services: an API, background workers, and supporting pieces such as Redis. Its data lives in a managed database that has to stay inside a private network the company controls, and the system operates in a regulated setting where identity, audit trails and key management are not optional extras.

Before choosing how to run those containers, the more basic question is which kind of platform should host them at all. The options fall into three families: a major cloud provider (AWS), a platform as a service (such as Vercel, Railway or Render), or a VPS provider such as DigitalOcean. This decision is about the hosting platform only. The choice of orchestrator on top of it is covered in a separate ADR.

## Why AWS, and not a PaaS or a VPS

Four alternatives were weighed: Vercel, Railway and Render (platforms as a service), and DigitalOcean (virtual servers plus managed services). All four are good products for the right job. The question was about fit, for a regulated financial system.

| Criterion | AWS (ECS on Fargate) | Vercel | Railway | Render | DigitalOcean |
| --- | --- | --- | --- | --- | --- |
| Runs API, workers and Redis | Yes | Functions and stateless HTTP containers only (Not for long-running workers) | Yes | Yes | Yes |
| Private path to a database in the company's own VPC | Native, same VPC | Secure Compute with VPC peering, Enterprise plan only | Private network inside Railway. No customer VPC peering | Private network inside Render. No VPC peering into a customer account | Own VPC on DigitalOcean, not an AWS VPC |
| Per-workload identity and account audit trail (IAM, CloudTrail, KMS) | Native | Not applicable | Team roles and platform logs | Team roles and platform logs | Team roles, firewalls and VPC. Narrower set of security services |
| Orchestration without Kubernetes | ECS | Serverless | Handled by the platform | Handled by the platform | Self-built on Droplets, or managed Kubernetes |
| Operational burden | Low | Low | Lowest | Low | Higher unless on managed Kubernetes |

AWS was also not the cheapest here. Railway and DigitalOcean cost less at this size, and Render lands about level. However, AWS won and three things influenced the decision:

1. **The VPC requirement.** The database sits in RDS inside the VPC. Render and Railway (and Fly.io) offer private networking only inside their own platforms, and none of them supports VPC peering into a customer cloud account. Compute that cannot join the VPC means reaching the database across the public internet or through extra tunnelling, which defeats the reason for putting it in the VPC in the first place.

2. **Depth of control.** The compliance mapping in the companion ADRs ie. [Why ECS on Fargate](why-ecs-on-fargate.md) and [Why RDS](why-rds.md), leans on per-workload IAM roles, CloudTrail and KMS. PaaS platforms offer team roles and platform logs, not an account-level audit trail.

3. **One provider chain.** Database, keys, secrets, logs and compute all sit under one shared-responsibility model. Fewer vendors to assess is itself a compliance control (vendor management).
