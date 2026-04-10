# SEV-1 INCIDENT REPORT: Risk of (Unreserved Funds in the Payment Authorization Flow)

**Severity Level:** SEV-1 (financial integrity; severity increases with settlement lag) 


## 1. Executive Summary

An audit review of Ledgerline's balance model, found that the authorization step never reserved funds. Accounts carried a single `balance` column that changed only at settlement. When authorization and settlement happened close together this was tolerable, but once settlement began to lag well behind authorization (see [Incident Report 2](/docs/incidents/002-high-throughput.md), where the load test left transactions at `authorized` and the settlement backlog took hours to drain), the balance check at authorization was reading a number that was already spoken for.

In that gap, nothing stopped a sender from starting a second transaction against funds already committed to a first. The receiving side had the opposite problem: their balance did not move until settlement, so there was no way to show that money was on its way.

This is a ledger integrity issue rather than a performance one. The system could authorize transfers it had no guarantee of being able to settle, and tell platforms those transfers had succeeded. The remediation ([ADR-009](/docs/adr/009-hold-funds-and-categorize-balances.md)) splits the balance into settled, pending-out, pending-in, and a derived available figure, and places the hold during authorization.


## 2. Threat Mechanics: The Spendable-Balance Illusion

The main problem is that a single number was asked to mean two different things: how much money is in the account (settled balance), and how much of it can be spent right now (available balance).

- ## The double-spend window.
    Authorization checked the balance but wrote nothing. Illustrative case: an account holds 100, and two transfers of 80 are submitted before either settles. Both see a balance of 100, both pass, and both are authorized. Only one can settle without overdrawing the account.

- ## Concurrency makes it worse.
    With several authorization workers running in parallel (the auth queue ran at concurrency 4), two authorizations for the same sender can read the same balance at the same moment. Even without settlement lag, a read-then-act pattern with no reservation is race-prone.

- ## No visibility for the receiver.
    Incoming funds were invisible until after settlement. This is not a loss risk, but it leaves platforms unable to show end users (accounts) that money is  in flight.
   
- ## The exposure scales with settlement lag.
    The exposure is as long as the gap between authorization and settlement. Under the backlog seen in load testing, that gap was measured in hours, so each unreserved authorization stayed exposed for that long.


## 3. Root Cause Analysis (The 5 Whys)

| Inquiry Level | Finding |
| --- | --- |
| 1. Why could a sender commit the same funds twice? | The balance check at authorization read a figure that did not reflect funds already committed to other in-flight transactions. |
| 2. Why did it not reflect back to them? | Authorization did not write anything to the account. The single `balance` column changed only at settlement. |
| 3. Why was balance written only at settlement? | The data model assumed settlement would follow authorization quickly, so the gap between them was treated as negligible. |
| 4. Why did that assumption go unchallenged? | Nothing measured or constrained the authorization-to-settlement gap. When settlement lag grew ([Incident Report 2](/docs/incidents/002-high-throughput.md)), the model's assumption quietly stopped being true. |


## 4. Blast Radius & Regulatory Exposure

- #### Overdrafts and negative balances.
    Accounts could be committed to more outgoing value than they held. The loss lands on whoever bears the shortfall: the integrated platform, the sponsoring bank, or the ledger operator, depending on the commercial arrangement.

- #### Cross-tenant spread.
    The flaw affects every integrated platform, since all share the same balance and authorization logic.

- #### Reconciliation breaks.
    Authorized-but-unreservable amounts make it harder to reconcile the ledger against what platforms believe they sent.
    This literally breaks the core model of the business.


> This report does not claim a realized double-spend, because there was no live customer traffic. The defect is established by the design of the balance model, and the exposure window scales with the settlement lag measured in [Incident Report 2](/docs/incidents/002-high-throughput.md).



## 5. Remediation Strategy 

*Note: Full technical implementation details are logged in [ADR-009 (Categorize Balances and Hold Funds at Authorization)](/docs/adr/009-hold-funds-and-categorize-balances.md).*

The single balance was split into four figures, and funds are now held at authorization instead of being touched only at settlement:

- `settled_balance`: the actual money in the account.
- `pending_out`: money waiting to leave the account (the sender's holds).
- `pending_in`: money waiting to enter the account (the receiver's incoming funds).
- `available_balance`: `settled_balance - pending_out`. It is a database-generated column and is never written directly, so no code path can store a value that disagrees with its inputs.

All day-to-day arithmetic (showing balances, purchases, initiating transactions) reads `available_balance`. The authorization step now checks that `available_balance` covers the amount, increases the sender's `pending_out`, increases the receiver's `pending_in` (which does not change the receiver's `available_balance`, since money that has not arrived cannot be spent), and then authorizes. Settlement updates both accounts' `settled_balance` and clears the matching pending amounts.

Worked example, transfer of 30:

| Step | Sender (settled / pending out / available) | Receiver (settled / pending in / available) |
| --- | --- | --- |
| Before | 100 / 0 / 100 | 50 / 0 / 50 |
| After authorization | 100 / 30 / 70 | 50 / 30 / 50 |
| After settlement | 70 / 0 / 70 | 80 / 0 / 80 |

<br>

A database migration is required to add the new columns (existing `balance` values become `settled_balance`, both pendings start at 0), rename every `balance` reference to `available_balance`, and add the derived column in Postgres.


## 6. Residual Risk

ADR-009 closes the core gap, but several conditions determine whether the fix is actually safe.

- #### Check-and-hold must be atomic.
    If the balance check and the hold are separate statements, two concurrent authorizations can still pass the same check. This needs a conditional update or a row lock, and should be verified in the implementation and tested under concurrency.

- #### Settlement must be a single transaction.
    Updating `settled_balance` and clearing the pendings must happen together, or there is a window where an amount counts as both settled and pending.

- #### Replay can double-hold.
    If a task is redelivered or retried internally, a replayed hold takes the funds twice. Platforms supply an idempotency key, but whether the system needs its own guard for internal replays is an open question. This interacts directly with [Incident Report 4](/docs/incidents/004-silent-payment-loss.md), where early acknowledgment and the move to redelivery and retries change how often replays occur.

- #### Rename and `pending_in` risks.
    A missed `balance` reference either breaks loudly or quietly reads the wrong figure. Separately, `pending_in` is informational and must never feed spending arithmetic; a bug that did so would let users spend money that has not arrived.