# ADR: Logging & Basic Observability 

## Status 
Accepted


## Context

With authentication, authorization, and rate limiting in place, logging was the natural next thing to work on. The first three focused on what access and how much access was granted to consumers, thereby solving the initial security vulnerabilities. Logging answers what actually happened once they're in, and that gap needed closing before it became a scalability problem. The old approach (stdlib `logging`, string-formatted messages, no consistent structure) was fine for the current system, but it wasn't going to tell anyone anything useful once performance under scale became the thing that mattered. Specifically:

1. Not just knowing something broke, but understanding how the system behaves under real load, which is  where the bottlenecks actually live.
2. Whether the system holds up as traffic scales, not just whether it works today.
3. Accountability for every single request that comes into the system, from the moment it lands to the moment a response goes back out.

This step formed a natural transistion from basic security to setting the foundation for scalability.

## Decision

### 1. StructLog over the standard `logging` module

**Structlog** is used in place of Python's logging, with everything logged as JSON dicts rather than formatted strings. This provides:

- Structured, machine-parseable output from day one instead of retrofitting log parsers later.
- **Proper context binding** - request-scoped fields (request id, trace id, route, etc.) are bound once and automatically attached to every subsequent log line in that request's lifecycle, instead of being repeated (or forgotten) manually on every log call.

This alone made a big difference in how usable the logs are once they hit a log aggregator, filtering by `trace_id` or `route` is now trivial instead of a regex exercise.


### 2. Payment lifecycle timestamps

For the payments flow specifically, the system previously had `created_at` and `updated_at` only hence, we had no way of tracing the time taken to authorize or settle the transaction.

The flow looks like this:

```
Request In ──▶ Payment Auth ──▶ Settlement ──▶ Settled ──▶ Request Out
```

Initially, we introduced `decisioned_at` and `settled_at`, where:
  -  decisioning = authorized / declined (failed)
  - settled_at = time of settling 

However, the scenario (if decisioning = declined ) would mean that there was no settled_at, so how would we differentiate between a 'declined transaction' and an authorized transaction that failed on settlement ?

Therefore, to tackle this, explicit lifecycle timestamps were introduced: `authorized_at`, `declined_at`, `settled_at`. 

Now, if `settled_at` is NULL, it can point to 2 things:
1. A transaction was declined on auth (presence of a `declined_at` timestamp)

2. A transaction was authorized but failed on its way to settlement (presence of an `authorized_at` timestamp) 

   
We maintained `updated_at` for audit purposes; ie. if something has settled or auth declined, updated at should match that time !

Stamping each transition allows time spent *between* each step to be measured, not just total request duration. This is what actually surfaces where latency is creeping in; auth, settlement, or a round trip to a downstream provider, instead of just "the request took 4 seconds" with no further insight.


### 3. Request-scoped logging middleware

This was our first instinct and decision when it came to thinking about duration, latency and basic observability.

Middleware wrapped every incoming request and:

- Generated a unique **request id** for each request.
- Tracked **start time and end time**, so duration was captured for free on every request.
- Bound the request id into the response, so a response could be tied back to exactly what happened server-side for that call; no guessing which log lines belong to which request when things are interleaved under concurrent load.

It was later noted that, despite this being a really good idea, we could offload the complexity to battle-tested industry grade tools (which were still relatively easy to implement and use) which lead us to our next step: OpenTelemetry


### 4. OpenTelemetry for tracing, structlog for logs

Two approaches to OTel instrumentation were considered:

- **Manual instrumentation** - hand-writing spans using the OTel libraries. More granular control, but every container and code path requires someone to remember to instrument it, competing with everything else on the roadmap.

- **Auto-instrumentation** - running `opentelemetry-instrument` as the entrypoint wrapper for every container built from the Dockerfile (the API container, and each queue worker's container).

Auto-instrumentation was chosen. It provides tracing coverage across the whole system immediately, without every service owner hand-rolling spans, freeing effort for the parts of observability that actually need human judgement (dashboards, alerting thresholds, which spans matter) rather than boilerplate instrumentation.

Also decided to focus on traces and logs for now, then metrics later when we actually need them.


### 5. Jaeger as the local trace backend

A local **Jaeger** collector was used as the tracing backend, configured to filter out noise (health checks, internal polling, etc.) so what's visible is signal (real request traces) instead of a flood of spans nobody cares about. 

This worked fine as a first pass and validated that the tracing approach was sound, but it only gave us traces; logs still lived elsewhere, and metrics weren't part of the picture at all (we'd earlier on stated they'd be "worked on later"). 

Running it as a standalone piece also meant one more thing to maintain in isolation rather than as part of observability as a whole.


### 6. Grafana LGTM stack for the unified observability backend

It was decided, to move on from Jaeger and onto the Grafana LGTM stack, and the introduction of 'metrics observability' is the big shift.

Metrics were deliberately deferred earlier, and LGTM is what allows deferral to end. CPU time, memory/RAM usage, and other resource-level signals are now available alongside traces and logs, instead of those living in a separate system or not existing at all.

A few things made this the right call over sticking with Jaeger plus a separate metrics tool:

#### - Unified
One stack for traces, logs, and metrics means one place to correlate all three instead of jumping between tools to reconstruct what happened.

#### - Lightweight 
Runs without the overhead of standing up and maintaining several disconnected backends.


### 7. Platform Tracing middleware

Middleware wraps every incoming request and:

- Tracks the `platform_id` for each request.
- Binds the platform id into each trace making easier to filter traces by the caller.
- Binds the trace id into each response, so a response can be tied back to exactly what happened server-side for that call.


## Consequences

#### Positive
- Any request can be traced end-to-end via its trace id, across apis, database and mutliple queues enabling us to EASILY keep track of the entire lifecycle of the request
- Latency questions can be answered with actual data, graphs (from Jaeger UIs) and within business logic (payment lifecycle timestamps).
- Onboarding a new backend to collect telemetry data is now a Dockerfile change, not a per-service engineering effort.


#### Negative
- Auto-instrumentation gives breadth, not always depth. Some spans may be too coarse to diagnose subtler issues; manual spans will need to be added selectively as those gaps show up.
- Auto-instrumentation also introduces the idea of adding processors to filter out NOISE because it logs and traces everything ! (Even a simple `SELECT ledgerline_db` query)
- Jaeger is local for now; it's meant to be revisited if/when durable, long-retention trace storage or multi-environment aggregation is needed.
- Structured logging increases log volume (and cost, wherever they get shipped to); worth monitoring as adoption spreads and scale increases.