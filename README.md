# Ledgerline

## What it is
Ledgerline plays the role of payment infrastructure: other businesses would call its API to move money between accounts. A platform submits a transaction (between its users' accounts) and gets an answer immediately; Ledgerline authorizes and settles each one in the background and records every settled transfer as a pair of immutable (append-only) double-entry ledger entries.


>Ledgerline is build to mimic a highly critical production environment to display the issues, failures and weak points (such as at-least-once delivery, retries, idempotency and cache expiry) that come with real-world usage. 
  It is based on real BaaS architectures but it is not a real company nor does not move real money.
  Read more on [Ledgerline: The Profile](/docs/COMPANY.md)


The full reasoning, known gaps, and design decisions are in [Ledgerline: The Architecture](docs/ARCHITECTURE.md).



## Quickstart

![demo](docs/demo.gif)

Start the stack:

```bash
docker compose up --build
```


### 1. Create an platform

```bash
ORG_ID=$(curl -s -X POST localhost:8000/platforms \
  -H 'Content-Type: application/json' \
  -d '{"name":"Acme Bank"}' | jq -r .id)
```


### 2. Create an API key
Every other endpoint authenticates with this key.

> ⚠️ **The key is shown only once.** It cannot be retrieved again, so store it somewhere safe (a password manager or secrets manager, never in git). If you lose it, rotate it (get a new one) and update your clients.

```bash
API_KEY=$(curl -s -X POST localhost:8000/platforms/$ORG_ID/keys | jq -r .key)
```

The key is now in your shell variable, and all later requests send it as a
bearer token: `Authorization: Bearer $API_KEY`.


### 3. Create two accounts

Accounts are created with an initial balance.

```bash
curl -s -X POST localhost:8000/accounts \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"id":"acct_alice","initial_balance":"10000.00"}'

curl -s -X POST localhost:8000/accounts \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"id":"acct_bob","initial_balance":"10000.00"}'
```

### 4. Move money

```bash
# move 50.00 from alice to bob
curl -s -X POST localhost:8000/transactions \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -H 'X-Request-ID: demo-1' \
  -d '{"idempotency_key":"demo-1","from_account_id":"acct_alice","to_account_id":"acct_bob","amount":"50.00", "currency":"USD"}'
```


### 5. Watch it settle

Settlement takes ~30 s by default.

```bash
curl -s localhost:8000/transactions \
  -H "Authorization: Bearer $API_KEY"                  # status: "settled"

curl -s localhost:8000/accounts/acct_alice/balance \
  -H "Authorization: Bearer $API_KEY"                  # 9950.00
```


### Try breaking it (based on issues encountered along the way)

- **Idempotency:** re-send step 4 with the same `idempotency_key`. You get the original response back, with no double charge.
- **Auth:** call any endpoint with no key, or a bad one, and you get `401`.
- **Tenant isolation:** create a second org and key, then use that key against these accounts. It can't see or touch them.



## API

| Method | Path | Purpose | Requires Authorization ? |
|---|---|---|---|
| `POST` | `/platforms` | Create a platform |No |
| `POST` | `/transactions` | Create a payment (`idempotency_key`, `from_account_id`, `to_account_id`, `amount`, optional `currency`) | Yes |
| `GET` | `/transactions/{id}` | Status and details of one transaction | Yes |
| `GET` | `/transactions` | List transactions, newest first (`limit`, `offset`) | Yes |
| `GET` | `/accounts` | List accounts | Yes |
| `GET` | `/accounts/{id}/balance` | Balance, served through the Redis cache | Yes |
| `POST` | `/api-key` | Create an API key (as a platform) |No |
| `POST` | `/api-key/rotate` | Rotates an API key and provisions a new one | Yes |
| `GET` | `/health` | Liveness and Redis check |No |


Every response carries an `X-Trace-ID` header (A trace already contains req id + platform id context). This links the initial request and its entire journey, to the response.


## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql://ledgerline:ledgerline@postgres:5432/ledgerline` | Postgres connection |
| `REDIS_URL` | `redis://redis:6379/0` | Balance cache (and Celery result backend) |
| `BROKER_URL` | `amqp://ledgerline:ledgerline@rabbitmq:5672/ledgerline` | RabbitMQ |
| `SETTLEMENT_PROCESSING_SECONDS` | `30` | Simulated settlement work per transaction |


## Documentation

| Doc | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, design decisions and their reasoning, known gaps |
| [docs/COMPANY.md](docs/COMPANY.md) | The fictional company this system belongs to, and why |
| [docs/incidents](docs/incidents) | Detailed reports on production incidents encountered |
| [docs/adr](docs/adr) | Records of Architecture decisions taken to mitigate risks and resolve incidents |
| [docs/experimental-reports](docs/experimental-reports) | Load Testing Deep Dives |


## Repository layout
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


NOTE: infra/networking workloads are handled in a different cloud repo ! This enables us to integrate our workload into an existing cloud setup (just like in production). For more details on the configuration, docs and security hardening of Ledgerline's cloud, check out [The Cloud Repo]()
```

## Status and limitations
Version 0.1. Settlement's "work" is currently a timed sleep, not a call to a bank.