# ADR 008: (Celery) Explicit Queue and Exchange Declaration

## Status
Accepted

## Context
Workers were pointed at a queue with `-Q queue_name`, and Celery quietly created a direct exchange and bound a queue to it. That works for a single queue, but it stops being fine the moment we start scaling past basic defaults and start exploring more intricate production features.

Three things pushed this.

First, authorization and settlement are already two workloads with very different shapes (different processing times, scopes etc) and the project is not going to stay at two queues. More will show up, and each one needs a clear place in the topology rather than an implicit one.

Second, failed tasks had nowhere to go. There was no dead letter queue, so a task that failed for good left nothing in the broker to look at or replay. Getting that behavior needs `x-dead-letter-exchange` set on the queues, which means declaring them explicitly with queue arguments. It can't be done through `-Q`.

Third, routing. Once the exchange and queues are explicit, the question becomes how a message finds its queue. The tempting shortcut was to send every task to the first queue (authorization) by default and skip routing keys altogether. That looks simple on day one and goes wrong the first time a third queue appears.

This ADR covers the topology that was picked, how routing keys are handled, and the dead lettering added alongside it.


**NOTE**: A business queue is a queue tied to real workload (has actual workers), like authorization or settlement, as opposed to a utility queue such as default or the DLQ that exists for plumbing.


## Decision

Exchanges and queues are declared with Kombu `Exchange` and `Queue` objects in the Celery config instead of being left to implicit defaults.

### 1. One main exchange, two business queues

A single direct exchange carries all task traffic, with the authorization and settlement queues bound to it. One exchange is enough while routing is a matter of "this task type goes to that queue". A second main exchange would just be one more thing to keep in sync with no behavior to show for it.

### 2. Routing key is the queue name

`task_routes` already binds every task to a queue, so each task knows where its message goes at the call site. No routing key gets passed around by hand. Each queue is declared with its own name as the routing key, so the binding between exchange and queue needs no separate vocabulary. There is no list of keys to maintain and no second mapping to keep consistent with the first.

Skipping routing keys isn't possible on a direct exchange, since a binding needs one. Making the key equal to the queue name gets the same result in practice: nobody has to think about routing keys.

Defaulting everything to the first queue was rejected. The project will grow past auth and settlement, and a catch-all that points at authorization means any new task that forgets its route silently lands in the wrong queue, behind the wrong workers, and looks like an auth problem. This was addressed in section 5.


### 3. Dead letter queue

Queues are declared with `x-dead-letter-exchange` pointing at a dead letter exchange. Failed tasks end up in a dead letter queue (DLQ), for auditing and observability: every failure is recorded, inspectable and retriable. Retries use the Celery workers already consuming the other queues, so there is no separate worker type just for replays.


### 4. The DLX is a fanout exchange

Fanout ignores routing keys, so `x-dead-letter-routing-key` never has to be set when assigning the dead letter arguments or policy to a queue. Without that argument RabbitMQ keeps the message's original routing key on dead lettering, which a fanout then ignores anyway. With a single DLQ there is nothing to route between, so fanout is also just the easier setup.


### 5. Explicit default queue

Celery always has a default queue. Left alone, it invents an implicit celery queue outside the topology declared above (which beats the whole point of explicit declaration). So the default is declared on purpose.

• Default queue: a third queue named default, declared on the same main exchange. It isn't tied to any business workload, so a forgotten route doesn't look like an auth or settlement problem.

• Strictness: `task_create_missing_queues = False` . A task routed to an undeclared queue fails loudly instead of Celery inventing a queue for it.



## Consequences

#### Positive

- Failures are recorded instead of vanishing. Anything that dies lands in the DLQ with enough context to audit and retry.
- Routing stays boring. A task names its queue in `task_routes`, the queue name is the routing key, and a new queue costs one declaration. No key bookkeeping, no hidden default.
- Declaring topology explicitly is a foundation, not just tidiness. `-Q` is fine for simple setups, but it limits control over the broker. Declaring queues, exchanges and bindings as Kombu objects unlocks the following, some of it not used yet:
  - **Dead letter exchanges.** In use now. This can't be configured from the command line at all.
  - **Topic and fanout exchanges.** Implicit queues are direct, one task to one queue. Broadcasting one event to several queues so different workers do different things with it (fanout), or routing on patterns like `task.email.*` (topic), requires the exchange to be declared explicitly.
  - **Broker-specific queue arguments.** Through `queue_arguments`: quorum queues for high availability, lazy queues to save RAM by writing to disk, and message TTL.

  Only the DLX is switched on today. The point is that each of the others becomes a config change on an existing declaration instead of a rewrite.



#### Negative

- Dead lettering only catches what the broker considers dead: rejected without requeue, expired, or overflowed. A task that raises and gets acked as usual never reaches the DLQ. How a failure turns into a reject (late acks, explicit `Reject`) has to be deliberate, or failures bypass the DLQ without anyone noticing.

- Queue arguments are fixed once a queue exists. The broker refuses to redeclare a queue with different arguments, so adding the DLX to queues that already exist means draining and recreating them, or applying it as a policy instead.

- The DLQ is a place failures pile up, not a place they get fixed. It needs a depth alert and a retention (TTL) decision, otherwise the audit trail turns into a slow leak.
