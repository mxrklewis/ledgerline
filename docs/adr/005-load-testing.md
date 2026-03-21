# ADR 005: Load Testing (Locust)

## Status
Accepted

## Context
The API has been running in production for a while now without any real issues. That's actually part of the problem this ADR is about. "Works fine" is a low bar when the traffic seen so far is a fraction of what's coming.

The system is heading into a growth phase where a couple of large prospective customers would each roughly double current transaction volume on day one if they onboard, and there's no clear picture of where the system falls over. The working theory is RabbitMQ, probably, under sustained write load, but a hunch isn't a capacity plan.

Up to now, "load testing" here has meant, running a hand-rolled `for` loop against a single endpoint and calling it good if nothing turned red. That approach revealed almost nothing about how the system behaves under realistic, sustained, mixed traffic.

A repeatable load test was needed that (a) generates traffic that looks
like the real usage pattern rather than a synthetic hammer on one route,
and (b) reports not just how fast the API responds but whether the
async processing behind it is keeping up (This second part was mostly done by Celery's `Flower` which helped us track queue lengths, speed of task processing, broker states and more)

This ADR covers the tool selected and the specific things built into the test to get there.


## Decision

Locust is used to build a load test [`locustfile.py`](/tests/locust-tests/README.md) that models the actual traffic shape rather than a
generic hammer test.


### 1. Model the actual data shape, not a flat endpoint list
Instead of just pounding `POST /transactions`, the test creates a pool of
platforms and accounts up front (outside the measured window) and has
each simulated user behave like a real integration would: pick one
platform, stick with it, and only transact between accounts that belong
to it. This is closer to how an actual customer's backend talks to the API,
and it's also just correct; the API doesn't allow cross-platform
transactions in the first place, so a test that ignored this would be
exercising a code path that doesn't exist in production.


### 2. Read-heavy task weighting
Balance checks and transaction listing are weighted well above account
and transaction creation. This was all intentional. A test that hits creates and reads evenly would be testing a system that doesn't resemble this one (or any normal system, honestly). Most of the traffic today is clients checking state, not changing it, and there's no reason to think that flips once the system is bigger.


### 3. Idempotency key replay
Real clients retry, this API's clients especially; the whole point of the
`Idempotency-Key` header on transaction creation is that a caller can
safely resend a request it's not sure succeeded. A load test that never
exercised that path would be shipping load test coverage for API traffic
that doesn't actually happen, with no signal on whether the idempotency check itself holds up under concurrent load. The test now deliberately replays a recently-used key a small percentage of the time and checks that the original result comes back, not a duplicate.



## Consequences

#### Positive

- The test now produces something closer to "here's roughly
  where things start to degrade" instead of "the happy path didn't
  crash." That's the whole point.

- The test lives in the repo as reviewable Python, so it can evolve with
  the API instead of rotting as a one-off script somebody ran once before
  a launch and never touched again.


#### Negative

- Locust's per-process throughput ceiling is real. Simulating load well
  beyond what a handful of worker processes can drive will require
  actually setting up distributed mode properly rather than
  bolting it on later.

- This still isn't a substitute for chaos testing, failover testing, or
  anything that involves actually killing a node mid-test. It shows
  capacity under normal-shaped load, not resilience under failure.
  That's a separate piece of work.