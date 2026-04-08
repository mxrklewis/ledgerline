# ADR 009: Categorize Balances and Hold Funds at Authorization

## Status
Accepted 


## Context

Accounts had a single `balance` column, and it only changed at settlement. That used to be tolerable when settlement would happen shortly after authorization. It is a problem now that settlement can lag well behind authorization: in the load test, transactions piled up at `authorized` and the settlement backlog took hours to drain. 

During that gap the money is promised but still sitting in the balance, so a balance check at authorization sees a number that is already spoken for. Nothing stops a sender from starting a second transaction against the same funds.

The receiver has the opposite problem. Their balance does not move until settlement either, so there is no way to tell them that money is on its way. They cannot spend it yet, but they should be able to see it.

So the balance needs to say more than one thing: what is actually in the account, what can be spent right now, and what is in flight in each direction. The authorization step also needs to do something it never did before, which is reserve the funds.


## Decision

The single balance is split, and funds are held at authorization instead of being touched only at settlement.


### 1. Split the balance

Three figures, backed by three columns plus one derived value:

- `settled_balance`: the actual money in the account.
- `pending_out`: money waiting to leave the account. Used by the sender.
- `pending_in`: money waiting to enter the account. Used by the receiver.
- `available_balance`: `settled_balance - pending_out`. Derived, never written directly.

Two pendings are needed, not one, so a sender's holds stay separate from a receiver's incoming funds. A single pending column cannot tell those apart.


### 2. `available_balance` drives all day-to-day arithmetic

Showing the balance, making purchases and initiating transactions all read `available_balance`. Anything that starts a transaction needs the most current picture, which means holds already taken out. Every `balance` reference in the code becomes `available_balance`.


### 3. `available_balance` is computed in the database

Postgres derives it from the other columns (a generated column). One less place to keep in sync, and no code path can write a value that disagrees with the columns it comes from.


### 4. Funds are held in the authorization step

The authorization queue now does this, which it never did before:

1. Check that `available_balance` covers the transaction amount.
2. If so, for the sender: `pending_out` increases by the amount, and `available_balance` drops automatically.
3. For the receiver: `pending_in` increases by the amount. `available_balance` stays where it was, since money that has not arrived cannot be spent.
4. Authorize the payment.


### 5. Settlement settles and clears

Once settlement completes, both accounts update `settled_balance`, and the matching amount is cleared from `pending_out` (sender) and `pending_in` (receiver). The clear matters: an amount that has already settled must not still count as pending.

Worked example, transaction of 30:

| Step | Sender settled / pending\_out / available | Receiver settled / pending\_in / available |
| --- | --- | --- |
| Before | 100 / 0 / 100 | 50 / 0 / 50 |
| After authorization | 100 / 30 / 70 | 50 / 30 / 50 |
| After settlement | 70 / 0 / 70 | 80 / 0 / 80 |

The sender's `available_balance` does not move at settlement, since the hold already took the money out. The receiver's rises only when the money is real.


### 6. Migrations

1. Add the new columns with a migration. Existing `balance` values become `settled_balance`, and both pendings start at 0.
2. Rename every `balance` reference to `available_balance`.
3. Add the derived `available_balance` in Postgres.


## Consequences

#### Positive

- Funds committed at authorization cannot be spent twice. The balance check sees holds, not just settled money.
- The receiver can see incoming money without being able to spend it.
- `available_balance` cannot drift from its inputs, because it is not stored by hand.
- Settlement leaves the sender's `available_balance` untouched, which makes it easy to sanity-check: if it moves at settlement, something is wrong.


#### Negative

- Check and hold have to be one atomic step, either a conditional update or a row lock. Checking in one statement and holding in the next lets two concurrent authorizations pass the same check.
- Updating `settled_balance` and clearing the pendings has to happen in a single transaction. Otherwise there is a window where an amount counts as both settled and pending.
- A hold with no owner is money locked forever. Every way out of `authorized` other than settlement (decline, failure, expiry) has to release both holds. That is not covered here and needs its own follow-up.
- Holds last as long as the settlement lag. With the backlog seen in the load test, a sender's `available_balance` stays reduced for a long time. Settlement throughput is now also a customer-visible number.
- Rollout has an awkward moment. Transactions already authorized but not settled when the migration runs have no holds. Either the settlement queue is drained first or those transactions get holds backfilled.
- The rename touches every reader. A missed `balance` reference either breaks loudly (if the old column is gone) or quietly reads the wrong figure (if it points at `settled_balance`).
- `pending_in` is informational. It is shown to the receiver and never enters spending arithmetic. A bug that lets it count toward `available_balance` would let people spend money that has not arrived.


## Open questions

Not decided by this ADR. Each needs its own answer.
- **Does authorization still need a task queue?** It now does a balance check, a hold and a card check, and the caller wants an approve or decline right away. A queue earns its place if authorization involves slow external calls, and adds latency and moving parts if it does not.
- **Who controls idempotency, the platforms or the system?** Platforms supply the `Idempotency-Key` on transaction creation today. The question is whether the system also needs its own guard for internal replays, such as task redelivery or DLQ retries, given that a replayed hold double-holds.
- **Where does the card validity check sit?** Checking before the hold means an invalid card never places one, and there is nothing to release.
