# SEV-1 INCIDENT REPORT: Silent Payment Loss from Premature Queue Acknowledgment (early ack)

**Severity Level:** SEV-1 (silent loss of financial work; severity is driven by the absence of any signal)


## 1. Executive Summary
An architectural review of Ledgerline found that the task queue workers were acknowledging messages to the broker before the work finished. The cause was a framework default: Celery's `acks_late` setting is `False` unless changed, which means a task message is acknowledged as soon as the worker begins executing it, not when it completes.

In practice this means that if a worker was interrupted partway through an authorization task, the broker had already been told the message was handled. It would not be redelivered, and nothing would record that it was lost. A transaction could be accepted by the API and then never processed, with no error, no retry, and no trace of what happened. The transaction would simply stop progressing, leaving funds and platform expectations in an indeterminate state.

The remediation was a single configuration change: `acks_late` was set to `True`, so a message is acknowledged only after the task completes and an interrupted task is returned to the queue for another attempt. The change is small, but it removes a silent data-loss path from a payment pipeline.


## 2. Threat Mechanics: Acknowledge First, Process Second

The vulnerability sits in the ordering of two events, and only shows itself when something goes wrong.

- #### The danger of early acknowledgment works.
    With `acks_late=False`, the broker marks a message as delivered at the moment the worker starts the task. From that point the broker holds no copy that it will retry.

- #### Common triggers are ordinary events.
    A container restart, a deployment that stops workers, a forced kill after a shutdown timeout, an out-of-memory termination, or a node failure can each interrupt in-flight tasks. None of these require an attack or an application bug.

- #### The failure is silent.
    No exception is raised, no message is returned to the queue, and there is no dead-letter record. The API had already returned an accepted response, so the platform believes the transaction is in progress.


## 3. Root Cause Analysis (The 5 Whys)

| Inquiry Level | Finding |
| --- | --- |
| 1. Why could an accepted transaction disappear? | The queue message was acknowledged before the task finished, so an interrupted task was never redelivered. |
| 2. Why was the message acknowledged early? | The framework default (`acks_late=False`) acknowledges at task start, and the default was never overridden. |
| 3. Why was the default never overridden? | Delivery behavior for financial tasks was not evaluated; framework defaults were accepted as suitable. |
| 4. Why did the loss go unnoticed? | The failure produces no error, retry, or dead-letter record, and there was nothing to show a task had started and not finished. |


## 4. Blast Radius & Regulatory Exposure

- #### Lost or stalled transactions.
    A transaction accepted by the API could stop progressing, with the platform and end user left waiting for an outcome that would never arrive.

- #### Indeterminate funds state.
    Depending on where in the flow a task was lost, funds could be left in an intermediate state. Following the introduction of holds ([Incident Report 3](/docs/incidents/003-overdraft-risk.md)), a lost task after the hold is placed would leave funds locked until manually corrected.

- #### Unknown loss rate.
    Because the loss leaves no record, the number of affected transactions could not be determined directly.

- #### Platform-wide.
    The queues are shared, so a worker interruption can affect work from any platform being processed at that time.

- #### Regulatory and compliance.
    Depending on jurisdiction, silent loss of payment instructions is likely to bear on obligations around accurate and timely execution of payments (for example under PSD2), completeness of processing under SOC 2 processing-integrity criteria, and the integrity of client-money records.



> This report does not claim realized transaction loss, because there was no live customer traffic. The exposure is established by the configuration: the loss window is the task runtime (about 30 seconds for settlement), so any worker interruption during processing would have dropped work.



## 5. Remediation Strategy

The remediation is one configuration change: Celery's `acks_late` was set to `True`.

| Behavior | Before (`acks_late=False`) | After (`acks_late=True`) |
| --- | --- | --- |
| When the message is acknowledged | When the task starts | After the task completes |
| Worker interrupted mid-task | Task is lost, no redelivery | Message returns to the queue and is delivered again |
| Delivery guarantee | At most once | At least once |
| Visible signal when work is lost | None | Not required: the work is retried |

This is a small change with a real effect, since it removes the silent-loss path without any change to task code or API behavior. The trade-off is that tasks can now run more than once if they are redelivered, so correctness now depends on tasks being safe to repeat.


## 6. Residual Risk

Late acknowledgment fixes the loss, and moves the risk to duplication. The following should be treated as open until verified.

- #### Tasks must now be idempotent.
    At-least-once delivery means a task may execute again after an interruption. For authorization this directly affects holds ([Incident Report 3](/docs/incidents/003-overdraft-risk.md)): a replayed hold takes the funds twice unless the task guards against it. Settlement tasks need the same protection against double settlement. Idempotency keys supplied by platforms cover API replays, but not internal redelivery.

- #### Tasks that fail with an exception are not covered.
    Late acknowledgment addresses interruption, not failure. By default, Celery acknowledges a task that raises an error, so a failed authorization is not retried or preserved. There is currently no retry policy and no dead-letter handling for these failures, and they need explicit design.

- #### Poison messages.
    A task that repeatedly crashes its worker will now be redelivered repeatedly. Retry limits and dead-lettering are needed to stop this from becoming a loop.