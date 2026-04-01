# ADR 007: Async

## Status 
Accepted 

## Related
[The Spike report](/docs/experiment-reports/001-bottlenecks-under-load.md) (based on our load tests)


## Context
The load test against a single API pod with synchronous endpoints where it plateaued at 24-27 RPS (~ 66 concurrent users). p50/p99 went from 1,600/2,600 ms at 84 users to roughly 16,000/17,000 ms at 400, while CPU sat at 18-23% and memory near 35%. 

That pattern is concurrency exhaustion, not compute exhaustion: each request held a worker for its full duration, and with the CPU mostly idle, that time was spent waiting on the database, the cache and the broker. The pod ran out of workers long before it ran out of CPU.

Making Ledgerline async is more than adding `async` in front of `def`. An async endpoint that calls one blocking function stalls the event loop for every request on that process, which is a worse failure than the sync version, where one slow request only holds one thread. 

So the change has to run through the whole path: endpoints, dependencies, database, cache, auth.


## Decision
The request path is async end to end, and the load test script changed so before/after comparisons are repeatable.


### 1. Endpoints, core and dependencies
Endpoints, functions and FastAPI dependencies are `async def`. Dependencies matter as much as handlers. A sync dependency runs in the threadpool and a blocking call hidden inside one still caps concurrency while looking async from the outside.


### 2. Main router
The main router and every router it includes use async handlers. 


### 3. Database
Async driver and async sessions. Async removes the worker cap, so the connection pool becomes the new limit and gets sized on purpose: pool size multiplied by the number of pods stays under Postgres `max_connections`.


### 4. Cache
Async cache client, for the same reason as the database. A sync cache call inside an async handler blocks the loop for everyone.


### 5. Auth
Verify API key and create key are async, since both hit the database. Verify used to be the source of the caller's id for other parts of the stack, which is what broke rate limiting (next item).


### 6. Rate limiting keys on a hashed token
SlowAPI's key function is sync and used to take the id from verify API key. Verify now awaits the database, and a sync key function cannot await. The fix is to hash the presented token (SHA-256) and use the digest as the identifier. That is pure CPU, needs no I/O and no async call, and is stable per key. Hashing, instead of using the raw token, also keeps credentials out of the limiter's storage keys.


### 7. `get_db` is split in two
`get_db` resolves auth and attaches the RLS context to the session. `get_db_public` does neither, and is for public endpoints. Which routes run under row-level security is now visible in the code, in the dependency each route declares.


### 8. Celery dispatch runs in the threadpool
Calling a Celery task publishes to the broker, which is a blocking network call. Inside an async handler that would stall the loop, so dispatch goes through `run_in_threadpool`. The workers themselves are unchanged.



## Consequences

#### Positive

- Concurrency is no longer tied to worker count. Waiting on the database, cache or broker no longer holds a worker, so the plateau should move well past the 66-84 user mark, and the 5-7 instance estimate from the load report should shrink with it.

- Rate limiting no longer depends on the database at all. The identifier is computed with no I/O.

- Public and authenticated database access is explicit instead of implied.

- The measurement setup is reusable. The next performance change gets compared the same way instead of arguing over noisy numbers.



#### Negative

- One blocking call in the path stalls every request on that process. A sync library, an accidental `time.sleep`, a heavy CPU loop. This needs a guard, such as blocking-call detection, since nothing fails loudly on its own.

- The limit moves, it does not disappear. The next candidates are the DB pool, Postgres itself, the event loop and CPU. The step results should show which one is next.

- A faster API means faster arrivals into the settlement queue. At concurrency 4 that queue sustains about (8 per minute), so a higher POST rate grows the backlog faster. End-to-end time-to-settle can get worse in the load test while API latency gets better. Async should never be judged on API numbers alone, which is why the second pass exists.

- The Celery threadpool is bounded (the AnyIO default is 40 threads). A slow broker can eat the pool and bring back the same queueing, one layer down.