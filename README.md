# Ledgerline

## What it is
Ledgerline plays the role of payment infrastructure: other businesses would call its API to move money between accounts. A platform submits a transaction (between its users' accounts) and gets an answer immediately; Ledgerline authorizes and settles each one in the background and records every settled transfer as a pair of immutable (append-only) double-entry ledger entries.


>Ledgerline is build to mimic a highly critical production environment to display the issues, failures and weak points (such as at-least-once delivery, retries, idempotency and cache expiry) that come with real-world usage. 
  It is based on real BaaS architectures but it is not a real company nor does not move real money.
  Read more on [Ledgerline: The Profile](/docs/COMPANY.md)


The full reasoning, known gaps, and design decisions are in [Ledgerline: The Architecture](docs/ARCHITECTURE.md).

**Stack:** Python 3.12 · FastAPI · SQLAlchemy 2 · PostgreSQL 16 · Redis 7 · RabbitMQ 3.13 · Celery 5.4 · Docker Compose



## Live App
To checkout the live API, see **[Ledgerline API ->](https://ledgerline.marklewis.me/docs)**



## Getting started

### Prerequisites

- Docker with Compose v2 (`docker compose version`)
- `make`
- `curl`

### To launch it

```bash
make initialize
```

Builds the images, starts the API, both workers, PostgreSQL, Redis and RabbitMQ, and waits until the API answers. When it prints `Ready.`, the system is up.

| URL | What |
|---|---|
| http://localhost:8000/docs | Interactive API docs |
| http://localhost:15672 | RabbitMQ management UI (`ledgerline` / `ledgerline`) |

Run `make docs` to open the API docs in your browser.


### See it work

![demo](docs/demo.gif)


### Stop, or start over

```bash
make down      # stop, keep the data
make fresh     # delete the database and start clean
```


## Commands

Run `make` with no arguments to print this list. `make start`, `make demo` and `make down` cover most days.

| Command | What it does |
|---|---|
| `make initialize` | Build, start everything, and wait until it is ready |
| `make fresh` | Delete the database and start clean |
| `make docs` | Open the API docs in your browser |
| `make start` | Start everything in the background |
| `make stop` | Stop everything, keep the data |
| `make ps` | Show what is running |
| `make reset` | Stop everything and DELETE the database |
| `make logs` | Follow the logs (make logs service=api for one service) |
| `make env` | Create `.env` from `.env.example` if it is missing |
| `make psql` | Open a Postgres prompt |
| `make redis-cli` | Open a Redis prompt |
| `make install` | Install Python dependencies into your active environment |
| `make load` | Run the Locust load test (needs locust and locustfile.py) |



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