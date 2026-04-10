# SEV-2 INCIDENT REPORT: Payment Flow Collapses Under Load

**Severity Level:** SEV-2 (escalates to SEV-1 under sustained or peak write load)


## 1. Executive Summary

During load testing of Ledgerline (a single API pod, see [Spike Report 001](/docs/experiment-reports/001-bottlenecks-under-load.md)), the ledger's payment flow was found to have a hard throughput ceiling far below what the integrated platforms can send. Every POST transaction cleared the authorization queue and then stalled in the `authorized` state. A backlog of more than 1,000 pending tasks accumulated in the settlement queue, and none of the transactions progressed to `settled`.

Two configuration and design choices compounded. First, the settlement queue ran with a worker concurrency of 1 against tasks that average about 30 seconds, turning a per-task cost into a serial tax on everything behind it. Second, API endpoints handle requests synchronously, so latency climbed roughly tenfold (p99 from 2,600 ms to about 17,000 ms) while CPU and memory stayed nearly flat. The result is a payment pipeline that works at low volume and degrades without any visible resource alarm once volume crosses a threshold.

Both causes were addressed: the settlement worker concurrency was raised from 1 to 4 ([ADR-006](/docs/adr/006-settlement-worker-concurrency.md)) and API was made async end to end ([ADR-007](/docs/adr/007-async.md)).


## 2. Threat Mechanics: The Serial Bottleneck

The failure is not a single defect but two independent issues that surface only under load and reinforce each other.

- #### Serial settlement (concurrency of 1).
    Settlement tasks take about 30 seconds each. With one worker, throughput is one task per 30 seconds, or roughly 2 per minute. Wait time is not a flat delay; it is (position in line) x 30 seconds. In the test, 90 POSTs arrived in about 4 seconds, and the last one would not settle for 90 x 30 s = 2,700 seconds (45 minutes). The observed 1,000-task backlog would take 30,000 seconds (8 hours 20 minutes) to drain even if all new traffic stopped.

- #### Synchronous API handling.
    Each request holds a worker for its full duration. Throughput plateaued at about 24 RPS at roughly 66 concurrent users, and beyond that more users bought no more throughput, only more waiting. At 84 users p50/p99 latency was 1,600 ms / 2,600 ms; at 400 users, with RPS unchanged, it was roughly 16,000 ms / 17,000 ms. CPU stayed between 18% and 23% and memory near 35%, so the limit was concurrency exhaustion, not hardware: with the CPU mostly idle, request time was spent waiting on the database, the cache, and the broker.

- #### Invisible at low volume.
    With few concurrent transactions, a concurrency-of-1 queue never accumulates a noticeable backlog. The defect only appears once write volume exceeds about 2 transactions per minute sustained, which is exactly the regime production platforms operate in at peak.

- #### Retry amplification (expected behavior).
     Clients that see multi-second or timed-out responses will retry. The ledger's idempotency key handling limits duplicate postings, but it does not tell a platform whether a timed-out transfer actually posted, and retries still add load to an already saturated pipeline.

Because all integrated platforms share the same pipeline, one platform's burst degrades settlement latency for every other platform.


## 3. Root Cause Analysis (The 5 Whys)

| Inquiry Level | Finding |
| --- | --- |
| 1. Why did transactions stall at `authorized`? | The settlement queue accumulated a backlog (1,000+ tasks) that it drained at roughly 2 tasks per minute. |
| 2. Why was the drain rate so low? | Settlement worker concurrency was 1, and each task averages about 30 seconds, so tasks were processed strictly one at a time. |
| 3. Why was concurrency 1? | The setting was left at its initial default and was never sized against a throughput target. The auth queue was set to 4, so the two stages of one pipeline had mismatched capacity. |
| 4. Why was it never sized? | No load test existed to expose it until [ADR-005](/docs/adr/005-load-testing.md), and there was no queue-depth monitoring that would have shown the backlog growing (see [Incident Report 5](/docs/incidents/005-zero-audit-trail.md)). |
| 5. Root Cause (Systemic) | Pipeline capacity was never derived from expected load. The rule (required worker concurrency >= write rate x task duration) was not applied to the settlement stage, and the synchronous API model meant request handling had no headroom either. |


## 4. Blast Radius & Regulatory Exposure

- #### Stalled funds movement.
    Transactions sitting in `authorized` are not settled. End users see pending transfers, and platforms cannot confirm completion. Under the observed conditions, the last of a 90-transaction burst would wait about 45 minutes, and a 1,000-task backlog about 8 hours 20 minutes.

- #### Platform-wide, not per-tenant.
    The pipeline is shared. A single high-volume platform, or a peak event such as end-month sales or a promotion, can degrade settlement for every integrated platform at once.

- #### Status ambiguity.
    Platforms that time out cannot tell whether a transfer posted, which drives support load, duplicate-submission attempts, and manual reconciliation.



> This report does not claim realized customer loss, because there was no live customer traffic. The quantified figures come from load testing of a production-representative environment, and the severity rests on what the design permits at realistic volumes.


## 5. Remediation Strategy Overview

*Note: Full technical implementation details are logged in [ADR-006 (Raise Settlement Worker Concurrency from 1 to 4)](/docs/adr/006-settlement-worker-concurrency.md) and [ADR-007 (Async)](/docs/adr/007-async.md)*

Two changes were made, one for each root cause.

#### 1. Settlement worker concurrency (ADR-006).

The settlement worker now runs with prefork concurrency 4. This was chosen as the cheapest limit to relax: a worker setting with no code change and no change to API behavior. The auth queue stays at 4, task code and pod count are unchanged, and concurrency 8 is deferred until worker CPU, memory, and database connection data exist.

| Metric | Concurrency 1 | Concurrency 4 | Change |
| --- | --- | --- | --- |
| Average settlement rate | \~2 tasks/min | \~8 tasks/min | 4x |
| Drain a 1,000-task backlog | 8 h 20 min | 2 h 5 min | -6 h 15 min (75%) |
| Last of 90 tasks settles | 45 min | 11.5 min | -33.5 min (74%) |
| Single task duration | 30 s | 30 s | None |

Individual tasks do not get faster; the wait in line shrinks. Concurrency 8 would save a further 62.5 minutes on the backlog but requires roughly one vCPU per process, doubling worker compute for a one-time gain, so it was not selected.

Known costs of the change: up to 4x per-process memory, roughly 4 cores of worker headroom if tasks are CPU-bound, and up to 3 additional database connections, which must be checked against pool size and `max_connections`.


#### 2. Async API (ADR-007).
The API is now async end to end, and the load test script was changed so before-and-after comparisons are repeatable. This is more than adding `async` to endpoints: an async handler that calls one blocking function stalls the event loop for every request on that process, which is worse than the synchronous case, where one slow request holds only one thread. So the change runs through the whole path:

- Endpoints and FastAPI dependencies are `async def`. Dependencies matter as much as handlers, because a blocking call hidden inside a synchronous dependency still caps concurrency while looking async from the outside.
- The main router and every router it includes use async handlers.
- The database uses an async driver and async sessions. Async removes the worker cap, so the connection pool becomes the new limit and is sized deliberately: pool size multiplied by the number of pods stays under Postgres `max_connections`.
- The cache uses an async client, for the same reason as the database.



## 6. Residual Risk

This remediation reduces the exposure but does not close it, and the report should not be read as stating otherwise.

- #### The queue is still bounded.
    At concurrency 4 the sustained settlement rate is about 8 tasks per minute. Any sustained write rate above that still grows the backlog without limit. The spike's conservative planning bound (24 write RPS x 30 s task duration) implies up to 720 concurrent settlement workers to hold the queue flat at the observed ceiling. Real write traffic is a fraction of that, but the true requirement is not yet established.

- #### The connection pool is the new thing to watch out for.
    Async removes the worker cap, so database connections become the limit. Pool size multiplied by pod count, plus the additional connections from settlement workers at concurrency 4, must stay under Postgres `max_connections`.

- #### Horizontal capacity.
    The spike estimates 5 to 7 API instances for 400 concurrent users at un-degraded latency, likely a ceiling that the async change is expected to reduce, though this is unmeasured.

- #### A blocking call can undo the gain.
    In an async path, a single blocking call stalls the event loop for every request on that process, which is a worse failure than the synchronous version. Every dependency in the API (endpoints, dependencies, database, cache, auth) must be non-blocking.