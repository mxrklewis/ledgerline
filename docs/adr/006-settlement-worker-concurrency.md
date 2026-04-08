# ADR 006: Raise Settlement Worker Concurrency from 1 to 4

## Status 
Accepted 

## Related
[The Spike report](/docs/experiment-reports/001-bottlenecks-under-load.md) (based on our load tests)

## Context

The load test ran against a single API pod with settlement queue concurrency at 1 (auth queue at 4). API throughput plateaued at 24-27 RPS. Every POST transaction cleared auth and stalled at `authorized`. Flower showed a backlog of over 1,000 pending tasks in the settlement queue.

Settlement tasks average about 30 s. With concurrency 1, throughput is one task per 30 s (~ 2 per minute.) Against that baseline:

- 90 POSTs arrive in about 4s. The last one settles after `90 x 30 s = 2,700 s (45 min).`
- A 1,000-task backlog needs `30,000 s (8 h 20 min)` to drain, assuming arrivals stop.


API pod CPU stayed at 18-23% and memory near 35%, so the API side was not hardware-limited. Clearly, settlement concurrency was the cheapest limit to relax: a worker setting, no code change, no change to API behavior (as opposed to going fully async first)


## Decision

Run the settlement worker with prefork concurrency 4.

- Keep auth queue concurrency at 4.
- Leave task code, endpoint behavior and pod count unchanged.
- Defer concurrency 8 until worker CPU, memory and DB connection data exist.



## Consequences

### 1. Time

Throughput = concurrency / 30 s, assuming task duration holds under parallel load.

| Metric | Concurrency 1 | Concurrency 4 | Change (1 to 4) | Concurrency 8 (not chosen) |
| --- | --- | --- | --- | --- |
| Average settlement rate | \~2 tasks/min | \~8 tasks/min | 4x | \~16 tasks/min |
| Drain 1,000-task backlog | 30,000 s (8 h 20 min) | 7,500 s (2 h 5 min) | -22,500 s (6 h 15 min, 75%) | 3,750 s (1 h 2.5 min) |
| Last of 90 tasks settles | 2,700 s (45 min) | 690 s (11.5 min) | -2,010 s (\~33.5 min, 74%) | 360 s (6 min) |
| Single task duration | 30 s | 30 s | none | 30 s |

<br>
NOTE: Individual tasks do not get faster. Instead, the wait in line shrinks.


#### Why 4 and not 8 ?
Concurrency 8 saves another 62.5 min on the backlogbut only with a core behind each process. CPU-bound prefork tasks need roughly one vCPU apiece, so 8 means doubling the worker pod from 4 to 8 vCPUs. vCPU is what is expensive here: double the compute spend for about an hour saved once.


### 2. Compute and cost
- **CPU:** Up to 4 child processes can be busy at once. If tasks are CPU-bound, the worker pod needs about 4 cores of headroom instead of 1.

- **Memory:** Up to 4x the per-process footprint

- **DB connections:** Up to 3 additional connections from the settlement worker, assuming one per child process. Check against pool size and `max_connections`.