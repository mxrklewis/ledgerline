# Spike Report 001: Bottlenecks Under Load 

## Status
Complete

## Context
As part of the work laid out as the foundation for phase 2 scaling, this spike used the Locust load test built in [ADR-005](/docs/adr/005-load-testing.md) to observe RPS, response times, CPU, and memory as concurrent users increase. The goal was to find where the system's bottlenecks actually are, rather than continuing to plan capacity off a hunch.

## Method
- 400 simulated users, ramped up at 1 to 2 users per second
- Traffic shape matches [ADR-005](/docs/adr/005-load-testing.md): platform-scoped users, read-heavy task weighting, idempotency key replay
    - RPS, response time - tracked via Locust UI
    - CPU, and memory - tracked via Grafana
    - Queue state - tracked via Flower (Celery's UI)
- Held steady at 250 users for a stretch before the ramp was extended out to 400

## Findings

### Throughput
RPS rose steadily and hit its first plateau around 24 RPS at roughly 66 concurrent users. From there it stopped behaving predictably: it dipped to 21, climbed to 26, bottomed out at its lowest observed point of 17 RPS at 138 users, then settled into a noisy band of roughly 22 to 27 RPS for the rest of the run out to 400 users. Once the ceiling was hit, more users didn't buy more throughput, they mostly just added noise around the same ceiling.

### Response times
This is where it gets ugly. At 84 users, just past the point RPS first plateaued, p50/p99 sat at 1,600 ms / 2,600 ms, slow but survivable. By 400 users, with RPS sitting in that same 22-27 range, p50/p99 had climbed to roughly 16,000 ms / 17,000 ms. Ten times the latency for the same throughput is the textbook signature of a saturated system: capacity stopped growing, so additional users didn't get served faster, they got queued longer.

### CPU and memory
CPU ran between about 18% and 23%, highest at the highest user counts. Memory stayed close to flat around 35%, peaking at 36.2%. Neither ever came close to exhaustion. Whatever capped throughput at ~24 RPS, it wasn't CPU or RAM, which matters a lot for the scaling math below.

### Stuck transactions
Every POST transaction made it through the auth queue and then got stuck at `authorized`. None of them progressed to settled. Checking Flower confirmed it: a backlog of over 1,000 pending tasks sitting in the settlement queue.

## Root Cause
Two issues, each easy to miss at low load, compound into the backlog above.

**1. API endpoints are synchronous.** Each request ties up a worker for the full duration of handling, and the CPU/memory numbers above back that up directly. If compute were the limiting resource, CPU and memory would have been the things climbing toward their own ceiling as latency exploded. Instead they stayed flat and low while p99 latency went up roughly 10x. That's concurrency exhaustion, not compute exhaustion: the process ran out of workers to hand requests to long before it ran out of CPU or RAM to run them with.

**2. Settlement queue concurrency is set to 1**, against 4 on the auth queue. On its own that's not automatically a problem, average settlement task duration is about 30 seconds, which is expected given the work involved. But a concurrency of 1 turns that 30 seconds from a per-task cost into a serial tax on everything behind it.

The math makes it concrete, and it's worse than it first sounds. Sending 90 POST transactions takes about 4 seconds at the observed 24 RPS ceiling (90 / 24 ≈ 3.75s). But with settlement concurrency fixed at 1, each task has to wait its turn behind every task ahead of it, one at a time, 30 seconds apiece. That's not a flat 30-second delay, it's (position in line) × 30 seconds. The 90th transaction, submitted roughly 4 seconds after the first, doesn't settle until 90 × 30 seconds later: 2,700 seconds, or 45 minutes, on top of whatever the response time itself already was.

Now scale that to what actually happened on this run. Flower reported a backlog of over 1,000 pending settlement tasks. At concurrency 1, clearing that backlog, even if every new request stopped arriving the instant it was observed, would take 1,000 × 30 seconds: 30,000 seconds, or about 8 hours and 20 minutes. A single afternoon's load test, at this concurrency setting, would take most of a working day just to drain.


## Scaling Estimate: How Many API Instances (Horizontal)
This test ran against a single API pod (container), so the 24-27 RPS ceiling observed can be read directly as one instance's practical throughput limit, not a blended number across multiple pods. That still makes what follows, an estimate rather than a formal capacity plan, since the test wasn't purpose-built as a scaling benchmark, but it's estimating off the right baseline.

Treating the observed 24-27 RPS ceiling, and the point where latency started climbing (roughly 66 to 84 concurrent users), as the practical saturation point of one API instance, the number of instances needed to hold 400 concurrent users at that same un-degraded latency profile is:

`instances needed = ceil(400 / per-instance saturation point)`

- Using 66 users as the saturation point: 400 / 66 ≈ 6.06 → 7 instances
- Using 84 users (the outer edge before latency really took off): 400 / 84 ≈ 4.76 → 5 instances

Call it 5 to 7 API instances, each provisioned the same as the one under test, to serve 400 concurrent users without latency climbing the way it did here.

That range comes with a useful side finding, though. CPU sat at 18-23% and memory at 35-36.2% throughout, even as p99 latency went up roughly 10x. That headroom means the bottleneck wasn't hardware, it was concurrency (Root Cause #1). Which means 5-7 instances is likely a ceiling, not a floor: fixing the synchronous endpoint issue could push the per-instance saturation point well past 66-84 users without adding a single pod, shrinking the instance count needed accordingly. Horizontal scaling and fixing the concurrency model aren't substitutes for each other, but they're not additive either; fixing the latter changes the input to the former's math.

### The same math for settlement workers
Here, the move is to use the same 24 RPS ceiling that was actually modeled, applied directly to `POST /transactions`, the endpoint that feeds the settlement queue. That's a deliberately conservative assumption: it treats the entire observed throughput ceiling as if it were transaction-creation traffic, which it wasn't, the test weighted reads well above writes. But it removes the need to know the exact split to get a usable number, and it plans against the ceiling rather than the average.

Same relationship as before: to keep the settlement queue from growing without bound, worker concurrency needs to be at least (write RPS) × (task duration). At 24 RPS and 30 seconds per settlement task, that's:

`24 × 30 = 720`

720 concurrent settlement workers to hold the queue flat against the full modeled throughput, against a current concurrency of 1. Even accounting for the fact that real write traffic is a fraction of that 24 RPS given the read-heavy weighting, this number is useful precisely because it doesn't depend on knowing that fraction: it's the concurrency the system would need if every request hitting the observed ceiling were a transaction write, which makes it a safe upper bound to plan against rather than a number that needs the exact task-weight split to trust.

## Implications
- This isn't an API capacity problem in the hardware sense. The API layer had CPU and memory to spare throughout; the bottleneck is architectural, not a resource ceiling.
- The stuck-transaction problem is invisible at low load by construction: with few concurrent transactions, a concurrency-of-1 settlement queue never accumulates enough backlog to notice. It only shows up once volume crosses a threshold, which is exactly the scenario this test was built to simulate.
- Current settlement queue configuration guarantees an unbounded backlog under any sustained write rate above roughly 2 tasks per minute. That's a hard architectural ceiling; no amount of added API instances fixes it, settlement workers need their own scaling conversation.
- Synchronous endpoints and settlement concurrency are two separate problems that happen to compound. Fixing one without the other likely still leaves a bottleneck, just a smaller one.

## Next Steps (proposed, not yet decided)
- Reassess settlement queue concurrency; establish what a safe ceiling actually is given whatever the settlement step depends on downstream (DB contention, external calls, correctness constraints around parallel settlement).
- Evaluate moving API endpoints to async handling to reduce per-request resource hold time and raise the per-instance saturation point ahead of any horizontal scaling decision.
- Write a follow-up ADR once a direction is settled, covering the concurrency change, any async endpoint work, and the resulting instance count, ahead of phase 2 rollout.
- Re-run this load test after remediation to confirm settlement lag no longer scales unbounded with request volume.