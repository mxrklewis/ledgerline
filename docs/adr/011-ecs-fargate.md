# ADR 011: Scalable ECS Fargate Compute Setup

## Status

Accepted

## Context

Ledgerline is a set of containerized services: an API, background workers, and supporting pieces such as Redis. They need somewhere to run on AWS with real orchestration (placement, restarts, scaling, rollouts) without taking on the weight of Kubernetes.

The options were:

- **Kubernetes (EKS).** Powerful, and also a lot of surface to own: cluster upgrades, add-ons, node management. More than the setup needs.
- **ECS on EC2.** Simpler than Kubernetes, but the hosts still need patching and capacity planning.
- **ECS on Fargate.** ECS handles the orchestration and AWS runs the hosts. No servers to patch, no cluster to upgrade.

ECS with Fargate is a widely used standard for containers on AWS. Since everything else already lives on AWS, it plugs straight into IAM, the VPC, load balancing, the container registry (ECR) and CloudWatch. For a distributed container setup it is the most natural fit.

This document records how the compute layer was set up and why. For why we chose ECS on Fargate, check out [ADR 002: Why ECS on Fargate](/docs/deployment/why-ecs.md)

## Decision

Run every service on ECS with Fargate, defined from a single map of services, with public and private services kept apart and an ALB as the only front door.

### 1. Services are defined as a map, split into public and private

The setup started as one map (a dictionary) of microservices, each with a name, an image and its resource provisions. Looping over the map made it easy to define a task for each service and create the matching ECS service. That worked flawlessly, and then ran into a basic problem: every service ended up in the same kind of subnet. Services were spread evenly, or all went to one kind, and there was no say over which went where. A Redis container, for one, cannot be allowed anywhere near a public subnet (assuming ElastiCache is not used).

The fix was to split the map into two categories, public and private, each with its own set of services.

### 2. Two kinds of task definitions, two kinds of services

The split gives two kinds of task definitions (public tasks, private tasks) and two kinds of services (public services, private services). A task definition is the blueprint: image, CPU, memory. A service keeps the desired number of tasks running and replaces any that fail. Public services deploy into public subnets and private services into private ones. The category in the map is the only thing that decides where a service lands.

### 3. A task execution role, so ECS can pull images and write logs

A Fargate task is started by ECS on the AWS side, not by a person holding credentials. Before a container can run, ECS has to fetch its image from ECR. While it runs, ECS ships its logs to CloudWatch, and it can read any secrets the task definition references. All of that is done with an IAM role attached to the task, called the **task execution role**. Without it the task cannot pull its image and never starts.

This role is used by ECS itself, not by the application code. Code that needs to call AWS on its own (reading from S3, say) uses a separate **task role**. Keeping the two apart means the application never inherits the permissions ECS needs to start it. The execution role gets only what it needs: pull from ECR, write logs, and read the specific secrets referenced.

### 4. Public subnets without public IPs

A public subnet is one with a route to the internet gateway. Resources in it still get private IPs only, because auto-assigning a public IP at launch is switched off on purpose. AWS now charges per hour for every public IPv4 address, so an address on every task adds up for no benefit. A subnet only becomes truly public when something in it is exposed to the internet, and here that is the ALB.

### 5. An ALB as the front door

The Application Load Balancer sits in front of the cluster as a reverse proxy, much like an ingress controller. A service is a group of tasks, each with its own IP. The ALB spreads internet traffic across those tasks and stops sending to any that fail their health checks. It also terminates SSL, so HTTPS ends at the ALB and only plain HTTP travels inside the system.

### 6. The ALB is built from an AWS ALB module

A module configures the ALB and its listeners in one go. It needs three inputs: the VPC id, the public subnet ids, and the certificate ARN used for SSL termination.


### 7. Container Insights on the cluster

Container Insights is switched on for the ECS cluster. It collects CPU, memory and storage metrics at the cluster, service and task level and writes them to CloudWatch as performance log events (with proper dashboards). 

It works on Fargate. AWS also offers an enhanced observability mode that adds task and container level metrics, and recommends it, so which mode is on is worth recording here.

This is metrics, not application logs. Container logs (what the application itself prints) are scheduled to be added later through CloudWatch Logs, so until then the application tier has no log trail of its own. 

The pieces are already in place: the task execution role carries the log permissions, and the CloudWatch Logs endpoint exists (item 9). Container Insights is billed as custom metrics plus the log events it ingests, so the bill grows with the number of services and tasks.


### 8. ECR as the image registry, connected to Docker

Images live in ECR, AWS's private container registry. The Docker image is built, tagged and pushed to an ECR repository, and every task definition points at that image. 

Tasks pull from ECR at startup using the task execution role, so no registry credentials are stored anywhere. ECR sits in the same account as the rest of the setup, so access to images is controlled by the same roles, and pulls stay on the AWS network through the endpoints.

ECR also offers image scanning on push, tag immutability and lifecycle policies that expire old images. All three are switched on, and the ECR checks listed under compliance track them.


### 9. VPC endpoints, because Fargate is private
Tasks have no public IP, so they cannot reach AWS services through the internet gateway. Four endpoints give them a private path instead:

- **ECR API** (`ecr.api`): authentication and image metadata calls.
- **ECR Docker** (`ecr.dkr`): the registry endpoint that serves image manifests and layer requests.
- **S3**: ECR stores image layers in S3, so layer downloads go through it. A gateway endpoint is free and is added to the route tables.
- **CloudWatch Logs** (`logs`): where task logs and Container Insights data are sent.

Traffic stays on the AWS network and never touches the internet gateway. All four are needed. With any one missing, a task cannot pull its image and never starts. Each additional AWS service the tasks call (Secrets Manager, for example) needs its own endpoint.


## Consequences

#### Positive
- No servers to patch and no cluster to upgrade. AWS runs the hosts.
- Where each service runs is a deliberate choice, made once in the map.
- One front door. The only thing exposed to the internet is the ALB.
- Everything stays inside AWS tooling: IAM, VPC, ECR and CloudWatch work together without glue.


#### Negative
- Traffic inside the VPC is plain HTTP, since SSL ends at the ALB. Fine for many workloads. Regulated data may need the ALB to re-encrypt traffic to the tasks.
- Fargate costs more per hour than the same capacity on EC2; This is the price of not managing hosts.