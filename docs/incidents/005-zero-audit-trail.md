# SEV-2 INCIDENT REPORT: Zero Audit Trail (No logs, traces or metrics)

**Severity Level:** SEV-2 


## 1. Executive Summary
After an audit, it was found that Ledgerline had no operational visibility. The system wrote no application logs, so there was no record of what requests came in, what the system did with them, or how it behaved under load. There was no request tracing, no resource-level metrics for the API or queue workers in either development or production, and the payment records carried only `created_at` and `updated_at`, which made it impossible to measure how long authorization or settlement took.

This matters more than its severity rating suggests, because it is the reason the other four reports went unnoticed. A system that does not record what it does cannot reveal that it is accepting unauthenticated requests, silently dropping tasks, stalling settlement for hours, or authorizing transfers against unreserved funds.

ADR-004 closes the gap going forward with structured logging, request and trace identifiers, payment lifecycle timestamps, automatic distributed tracing across the API and every worker, and a unified traces, logs, and metrics backend.


## 2. Threat Mechanics: The Missing Record

The defect is an absence, so its effects show up as things the organization could not see or prove.

- #### No application logs at all.
    Nothing was written that described requests or system behavior. "What actually happened?" had no source of truth.

- #### No attribution per request.
    Without a request identifier, trace identifier, or caller identifier bound to activity, even a log line would not have been tied to a specific request or platform.

- #### No timing inside the payment lifecycle.
    With only `created_at` and `updated_at`, the system could not measure time spent in authorization versus settlement, or distinguish a declined transaction from an authorized one that failed on its way to settlement. A settled-at value of NULL meant nothing on its own.

- #### No resource or performance metrics.
    Without CPU, memory, or throughput visibility, capacity problems like the ones in [Incident Report 2](/docs/incidents/002-high-throughput.md) could only be found by deliberately load testing, not by watching production.

- #### No audit trail.
    The system could not demonstrate accountability for requests that entered it, which is a basic expectation for a financial system.

<br>

How this amplified each of the other reports:

| Report | What the visibility gap meant |
| --- | --- |
| 1. Missing authentication and authorization | Exploitation cannot be ruled out retroactively: no log of who called what, and no platform identifier tied to requests. |
| 2. Throughput collapse | Backlog growth and latency were invisible in production and only surfaced through a purpose-built load test. |
| 3. Unreserved funds | No record to reconstruct whether concurrent authorizations overspent an account during the exposure window. |
| 4. Premature acknowledgment | A dropped authorization task left no trace, so the loss rate is unknown. |


## 3. Root Cause Analysis (The 5 Whys)

| Inquiry Level | Finding |
| --- | --- |
| 1. Why were other reports not detected earlier? | Nothing in the system recorded or measured the behavior that would have revealed them. |
| 2. Why was nothing recorded? | No application logs were written, there was no tracing, and there were no resource metrics for the API or workers. Payment records had no lifecycle timestamps beyond create and update. |
| 3. Why was observability absent? | Core functionality was prioritized first, and logging was sequenced as the next piece of work rather than treated as a launch requirement. |


## 4. Blast Radius & Regulatory Exposure

- #### Inability to prove non-exploitation.
    For [Incident Report 1](/docs/incidents/001-cross-tenant-data-exposure.md), the honest position is that exploitation can neither be confirmed nor excluded for the period before remediation.

- #### Extended detection and recovery times.
    With no signal, problems are found by customers or by chance. Mean time to detect and mean time to resolve are effectively unbounded.

- #### No forensic capability.
    If an incident were later suspected, there would be no records to investigate, and no basis to scope a notification or remediation.

- #### Regulatory and compliance.** 
    Auditors would likely question the absence of an audit trail for access to financial data. 


> This report does not claim that any specific incident went unnoticed. It states that the system lacked the ability to notice, which is a finding independent of whether anything occurred.


## 5. Remediation Strategy 

*Note: Full technical implementation details are logged in [ADR-004 (Logging & Basic Observability)](/docs/adr/004-logging-and-observability.md).*

The following was put in place:

1. #### Structured logging.
    Structlog replaces unstructured logging, emitting JSON records. Request-scoped context (request id, trace id, route, and similar fields) is bound once and attached automatically to every log line in that request's lifecycle, so logs can be filtered by `trace_id` or route instead of searched with regular expressions.

2. #### Payment lifecycle timestamps. 
    `authorized_at`, `declined_at`, and `settled_at` were added alongside `created_at` and `updated_at`. A NULL `settled_at` is now interpretable: a `declined_at` value means declined at authorization, while an `authorized_at` value with no settlement means the transaction failed on its way to settlement. Time spent between each transition can be measured, not just total request duration. `updated_at` is kept for audit and should match the latest transition.


<br>

More in the [ADR](/docs/adr/004-logging-and-observability.md)


## 6. Residual Risk

The core visibility gap is closed going forward, but the following remain open or are planned.

- #### History cannot be recovered.
    Visibility starts at deployment of this remediation.

- #### Log shipping to CloudWatch.
    Logs are intended to be sent to CloudWatch on AWS eventually. Until then, retention and durability depend on the current backend, which was described as local for now. 
    
    Durable, long-retention storage and multi-environment aggregation are not yet in place, and PCI DSS expectations for log retention should be checked against the target design.

- #### Sensitive data in logs.
    Structured logs in a payment system create the risk of recording personal or card-related data. ADR-004 does not address redaction or data classification, which should be reviewed before logs are shipped to additional systems.

- #### Log integrity and access.
    Access control to the observability stack and protection of logs against alteration have not been addressed in the ADR.
