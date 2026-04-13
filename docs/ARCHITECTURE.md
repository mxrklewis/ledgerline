# Ledgerline: Architecture

Describes the code as it stands: The architecture is a simplified, self-contained version of the production system. It is not a complete design for a real payments firm, and it is not a reference architecture for building one.  

For more information on what Ledgerline is, check out [Ledgerline: The Profile](/docs/COMPANY.md)

---

## 1. The System at a glance

The six parts are PostgreSQL (data), Redis (balance cache), RabbitMQ (two queues), the API, and two Celery workers. 

One payment moves through them like this:


```
  caller (authenticated)
    │  POST /transactions
    ▼
┌────────────────────────────────────────────────────────────┐
│ API                                                        │
│ ────────────────────────────────────────────────────────── │
│ 1. Save the transaction in PostgreSQL (status: submitted)  │
│ 2. Puts an "authorize" task on the authorization queue     │
│ 3. Reply 201 to the caller. The caller stops waiting here. │
└────────────────────────────────────────────────────────────┘
    │
    │ everything below happens in the background
    ▼
┌────────────────────────────────────────────────────────────┐
│ Authorization worker                                       │
│ ────────────────────────────────────────────────────────── │
│ 4. Does the payer exist AND have enough money?             │
│      no  -> status: declined. Stop.                        │
│      yes -> status: funds are "held"                       │
│              ie. the payer's available balance reduces but │
│              their settled balance remains intact until    │
│              settlement.                                   │
│                                                            │
└────────────────────────────────────────────────────────────┘
    │
    │
    ▼
┌────────────────────────────────────────────────────────────┐
│ Settlement worker                                          │
│ ────────────────────────────────────────────────────────── │
│ 5. Wait outs any network calls / settlement work           │
│      (simulated for 30 seconds [DEFAULT])                  │
│                                                            │
│                                                            │
│  In PostgreSQL:                                            │
│ 6. Write two ledger entries (a debit for the payer, a      │
│      credit for the payee)                                 │
│  7. Store and reflect the changes in the DB (update        │
│       settled_balances for both the payer and the payee)   │
│                                                            │
│                                                            │
│ 8. Store the two new balances in Redis (cache)             │
└────────────────────────────────────────────────────────────┘
```

Reads of `GET /accounts/{id}/balance` check Redis first and fall back to PostgreSQL.



## 2. Components

| Component | What it is | Its job here |
|---|---|---|
| **API** (FastAPI) | The HTTP server callers talk to | Validates requests, saves transactions, hands work to the queue, serves reads |
| **PostgreSQL** | The database | The source of truth: accounts, transactions and the ledger |
| **RabbitMQ** | A message queue | Holds tasks until a worker is free. Two queues: `authorization` and `settlement` |
| **Authorization worker** (Celery) | A background process | Checks that the payer has enough money |
| **Settlement worker** (Celery) | A background process | Moves the money: writes the ledger entries and updates the balances |
| **Redis** | An in-memory store | Caches account balances for 30 seconds so balance reads skip the database |


## 3. Features

- **Double-entry ledger.**
  
  Every settled payment writes one debit and one credit to an append-only table. Money is `Decimal`/`Numeric` throughout, never `float`.

- **Idempotency keys.**

  Implemented for all transaction creation.

- **Redis balance cache.**

  Cache-aside, 30 s TTL.



## 4. Life of a payment

```
client ──► API ──► PostgreSQL (insert, status=submitted)
            │
            └──► RabbitMQ ─► authorization worker ──► checks funds
                                   │ approved
                                   ▼
                             settlement queue ──► settlement worker ──► ledger entries + balances
                                                                         │
                                          GET /accounts/{id}/balance ◄── Redis cache
```

Status moves `submitted → authorizing → authorized → settling → settled`, or ends at `declined` if the payer is missing or lacks funds.



## 5. Data model

| Table | Purpose | Notes |
|---|---|---|
| `accounts` | Current balance per account | `Numeric(18,2)`. Money never touches `float`. |
| `transactions` | One row per payment request, with status and idempotency key | `idempotency_key` is indexed but **not unique** (deliberate, §7) |
| `ledger_entries` | Append-only record of money movement | Two rows per settled transaction. A third row for one `transaction_id` is a double-settlement. |

The ledger is the authority; `accounts.balance` is a convenience derivable from it. Amounts cross the JSON boundary as strings so `Decimal` precision survives. Schema creation (tables), Database Users (App role and Main role), schema revisions etc. are all created and applied via Alembic


## 6. Decisions and why

**Settlement runs on a queue, after the caller has its reply.** It is the slow, unreliable step, so running it in the request path would tie the API's latency to it.

A queue also lets settlement fail, retry and scale independently of the API.


**RabbitMQ with Celery rather than Kafka or SQS.** Per-message acknowledgement, redelivery, and a management API exposing unacknowledged and redelivered counts are exactly the mechanics that Ledgerline needs to ensure proper auditability, while also avoiding over-engineering. This is a fit-to-purpose choice, not a claim that it is the best broker for all payments firm at scale.


**Append-only double-entry ledger.** A partner bank's examiners need to know how a balance reached its value, not just what it is. An append-only log answers that and makes duplicated money movement detectable by counting rows.


**Redis cache-aside for balances.** Reads dominate real traffic; a 30 s TTL keeps hot accounts off Postgres.


**`Decimal` for money, strings on the wire.** Float rounding in money is a bug
class of its own and gives nothing to reconstruct here.


**Logs keyed by `transaction_id` and `platform_id`.** Diagnosing an incident means following one payment across the API and two workers; Binding these keys to the logs means searchability increases and incident response time decreases. The `platform_id` is also a compliance requirement: the partner bank's examiners need to be able to see all of one platform's payments in one place.


> These decisions above reflect the "base" decisions (or slight revisions of what the system already came with, before my audit). All major decisions, changes, incident responses and risk mitigation strategies can be found in [Ledgerline ADRs: Decisions transforming Ledgerline from "just works" to "excels in production"](/docs/adr).


## 7. Deployment

#### Local 
Docker Compose runs API, both workers, Celery UI (Flower), RabbitMQ, Postgres and Redis, an Observability atack

#### Cloud
Ledgerline is deployed on AWS utilizing Amazon ECS for container orchestration and Amazon RDS for database management.

Given that Ledgerline is financial infrastructure, "where to deploy" is primarily a risk and compliance governance decision rather than merely an infrastructure cost decision. From data privacy to high availability, A tier-1 cloud was needed to meet Ledgerline's strict standard.



## 8. Layout
```
app               
app/database       -   Handles all database related issues (db connections , models and Row Level Security (RLS) )
app/dependencies   -   Handles all API necessities (Auth, Rate-limiting, settings configuration etc)
app/routers        -   Separates the API into multiple scoped sections
app/workers        -   Handles Celery and Worker setups (all tasks live in task.py)
root               -  main.py (API)


infra
infra/compute      -  Configuration of ECS + Fargate, ECR etc
infra/database     -  Configuration and security hardening of RDS 
infra/networking   -  Configuration of the low level cloud network architecture (VPC, Subnets etc)
root               - main.py (calls the compute and db modules)


NOTE: infra/networking workloads are handled in a different cloud repo ! This enables us to integrate our workload into an existing cloud setup (just like in production). For more details on the configuration, docs and security hardening of Ledgerline's cloud, check out [Cloud Repo]()
```
