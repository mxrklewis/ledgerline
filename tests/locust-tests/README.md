# `locustfile.py` (Structure and Design)

## What this script targets

The application under test is Ledgerline API: An API with three resource types, accessed over HTTP with an API key.

Every request except platform creation and API Key Request carries an API key in Authorization header (`Authorization: Bearer <key>`), which the server uses both to authenticate the caller and to determine which platform's data it can see; accounts and transactions are scoped per platform, so one platform's API key can't see or transact with another platform's accounts.


## Top-of-file constants
- **`N_PLATFORMS`, `ACCOUNTS_PER_PLATFORM`, `STARTING_BALANCE`** 

   Control how much test data gets created before the load test proper begins.


- **`IDEMPOTENCY_REPLAY_PROBABILITY`** 

  A small chance (5% by default) that a transaction request deliberately reuses a recently-used idempotency key instead of generating a new one. Idempotency keys are a common pattern in payment-style APIs. Occasionally exercising that path means the load test isn't only ever sending "clean" traffic but, a more realistic mix, since real clients do retry.


- **`PLATFORM_POOL`** 

  A module-level list, populated once at startup and then only read from, never modified, while the test runs. This is  what makes it safe to share across many concurrent simulated users without needing locks: nothing is writing to it after setup finishes.


## `on_test_start`

This function runs exactly once, before Locust starts spinning up
simulated users. It:

**1. Creates test data.** 
It calls `POST /platforms` a fixed number of times (`N_PLATFORMS`), and for each platform created, calls `POST /accounts` several times (`ACCOUNTS_PER_PLATFORM`) using that platform's API key. The results (each platform's ID, API key, and list of account IDs) are stored in `PLATFORM_POOL`.

This setup step deliberately happens *before* the measured test phase,
using plain `requests` calls rather than Locust's own `client`, so it
isn't counted in the load test's statistics. 



## `LedgerlineUser` (The simulated traffic itself)

Two structural choices worth explaining:

Each simulated user is assigned one platform, once, for its entire
lifetime. It then only ever creates transactions between accounts that
belong to that same platform. This mirrors how a real caller would
actually behave: a single backend service integrating with this API
would authenticate consistently as itself, not switch identities between
requests.

**Tasks are weighted so reads happen more often than writes**
(`check_balance` at weight 6 and `list_transactions` at weight 3 versus
`create_transaction` at weight 5 and `create_account` at weight 1).


This reflects a common real-world pattern: most API traffic tends to be people or systems checking on existing state far more often than they create
new state. A load test with an even split, or one skewed toward writes,
would produce a traffic shape that doesn't resemble real usage.


The individual tasks:

| Task | Weight | Request | Notes |
|---|---|---|---|
| `check_balance` | 6 | `GET /accounts/{id}/balance` | Picks a random account from the user's own platform |
| `create_transaction` | 5 | `POST /transactions` | Picks two distinct accounts; occasionally reuses an idempotency key per `IDEMPOTENCY_REPLAY_PROBABILITY` |
| `list_transactions` | 3 | `GET /transactions?limit=20` | |
| `list_accounts` | 2 | `GET /accounts` | |
| `create_account` | 1 | `POST /accounts` | Adds a new account to the user's platform, growing its pool over time; models new signups on an existing platform rather than a static account list |

Higher weight means Locust selects that task more often. A task with weight 6 is chosen roughly three times as often as one with weight 2, and six times as often as one with weight 1.