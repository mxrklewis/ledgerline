# Ledgerline: Company & Product Profile

> ### What this document is
> A constructed company profile, built to give the `Ledgerline` project realistic business grounding; not a real company, and not modeled on one specific real company. 
>
>Every structural detail (business model, regulatory posture, team shape, scale) is grounded in how real Banking-as-a-Service / ledger-infrastructure
companies actually operate, so the numbers are plausible rather than
invented for effect. 
>
>It was built to make the engineering stakes legible, not a claim of real-world employment or affiliation.
---


## What Ledgerline is

Ledgerline is **payment infrastructure, not a payment app.** It doesn't have
direct consumers. Its customers are other businesses; platforms that need to move money between their own users and don't want to build a ledger, an
authorization engine, and a settlement pipeline from scratch, because that's
a multi-year regulatory and engineering undertaking, not a feature.

Concretely: a platform integrates Ledgerline's API, creates an `account` for
each of its users (a seller on a marketplace, a driver on a gig platform, a
contractor on a payroll product), and calls `POST /transactions` whenever
money needs to move between two of those accounts. Ledgerline handles
authorization, settlement, and produces the immutable ledger of record that
both the platform and its own auditors rely on.


## Who it serves
Ledgerline's ideal customer is a company for whom "move money between two
parties" is a *necessary supporting feature* of their product, not their
product itself:

- #### Marketplaces
  They need to pay out sellers after a sale, often split across multiple parties (seller, referrer, platform fee) in one logical
  transaction.

- #### Gig-economy & on-demand platforms
  Need fast, frequent, small-dollar payouts to a large number of individual workers.

None of these companies want to hold a money transmitter license or reason about double-entry bookkeeping correctness.


## Business model
Unlike a bank, Ledgerline doesn't hold funds overnight in this stage of the business. Settlement is same-day. 


## Regulatory posture
Ledgerline is **not itself a bank** and does not hold a money transmitter
license in every state. Like real BaaS companies, it operates under a
**partner bank model**: a chartered bank provides the actual regulatory coverage for money movement, and Ledgerline operates as their technology and compliance-monitoring layer under a formal program agreement. 

Audit trails, reconciliation accuracy, and transaction-level records: **the bank partner's examiners review Ledgerline's controls directly**, and a control failure isn't just an engineering incident, it's a finding in the partner bank's own regulatory exam.


## Scale

| Metric | Value |
|---|---|
| Platform customers (businesses integrated) | ~340 |
| End-user accounts across all customers | ~1.1M |
| Transactions processed | ~2.1M / month (~70k / day, non-uniform) |
| Total monthly transaction volume | ~$180M |
| Peak traffic pattern | Sharp burst 9–11am ET on weekdays (payroll/marketplace payout runs cluster here) |
| API availability SLA (contractual, to platform customers) | 99.95% |
| Authorization latency SLA | p99 < 300ms |
| Settlement SLA | same-day, target < 4 hours from authorization |


## Team & organizational context 
- ~45 employees total, ~14 in engineering, no dedicated SRE/platform team
  yet (infrastructure ownership sits with the backend team that also ships
  product features). 

<br>

---
*This document is used as the shared context for every code and architecture decision in the Ledgerline codebase*