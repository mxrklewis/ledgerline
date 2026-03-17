# ADR-003: Authorization (Introduces 'Platforms')

## Status
Accepted


## Context
Authentication has been solid for a while. It is clear who is making a request. What wasn't answered was, "what that request is allowed to touch". 

Current Constrains
- Some endpoints do a manual ownership check in the function

- A couple of endpoints operated on the assumption that "authenticated" and "trusted" are the same thing. They are not (which is what this feature tries to fix)

Also, the number of endpoints increase as the app scales up.


## Decision

### 1. New `platforms` table

Started as a place to put all platforms details (which are the main consumers of the API), none of which had a real home before (there existed only one singular accounts table). It turned out to double as the natural basis for multi-tenancy, so the two got folded into one table instead of building a second concept later for the same problem. This single decision ends up driving most of the rest of the ADR.

Now, A platform can register, create accounts and all accounts will be tied to their specific platform


### 2. Row-Level Security instead of `WHERE` clauses in the API layer

Tried the obvious thing first: add `WHERE platform_id = :current_platform` to every query at the API layer. It was clearly the easier choice and it worked amazingly right but I later realized it'd be an onboarding nightmare for any collaboraters or devs ie. someone fplatformets it on a new endpoint, or gets it wrong on a join. 

The same filter ends up copy pasted across every endpoint function creating dirty unnecessary repetition.

RLS moves the guarantee into Postgres itself, so a missed filter in application code becomes redundant instead of dangerous. A Platform ID (context) is set per request via a session variable and policies read from that.


### 3. `platform_id` propagation across the schema

Every table needs an `platform_id` column.
Handled per table, in order: 
- add nullable FK column to `platforms`, 
- enforce on new writes without validating the whole table up front, then add the RLS policy once the column is reliably populated. 


This idea brought about a natural smart separation

1. All records with `NOT NULL` on a table indicate records that were created pre-migration (Legacy Data)

2. A `CHECK (platform_id IS NOT NULL) NOT VALID;` applies immediately to anything new or updated

Therefore, existing rows are left alone until `VALIDATE CONSTRAINT` is run later.


### 4. Backfill existing accounts into platforms
Highest-risk step in the rollout, since there is no existing platform concept to backfill from. 

Approach:

- Accounts with no platform get a NULL platform, as a safe default that changes nothing from their point of view.

- In production, it would be required to communicate with current platform owners to have them resync their records. This would be the most effective step given the limited data that currently exists (nothing exists to help 'backfill'). 

Also, Ledgerline is a financial platform. Relying on AI and ML data backfilling introduces vulnerabilities that can completely break security and privacy compliance.

### 5. Cache Level Authorization
A platform id was added in all Redis functions to transform the key from `account:balance:{account_id}` to `account:balance:{platform_id}:{account_id}` ensuring everything at the cache level is scoped to only one platform.  


### 6. Implementation details that turned out to matter

A few things surfaced during implementation that are worth writing down explicitly, since they are easy to get subtly wrong.

#### a) App role vs. superaccount.

RLS silently doesn't work on a superuser. 

Migrations run under a superaccount role (via Alembic) and create the tables; the app connects as a separate, deliberately unprivileged Postgres role.

The use of `Base.metadata.create_all()` was deprecated, on purpose: if the app itself created its own tables it would own them, and RLS would need `FORCE ROW LEVEL SECURITY` just to apply to its own connections.

Alembic owns schema and table creation (though models are written in SQL Alchemy). The app just queries. Smaller blast radius if the app connection is ever compromised.


#### b) Policy definitions live outside the migration files.

RLS policies are written as a small set of Python helper functions in `database/rls.py`, then imported and called from the migration that needs them. 

Gets the visibility of having policy logic in one place under `database/`, without every migration file turning into an unreadable wall of raw SQL. 


#### c) F Strings over Bind Parameters
Policy names and table names are structural, not data, and Postgres does not accept bind parameters for identifiers used in DDL. 

The choice made was to use f-strings, which is fine specifically because they come from hardcoded values defined at migration-write time, never from user data


#### d) RLS is intentionally not applied to `api_keys`.
By the point an API key is being validated, there is no `platform_id` in scope yet, it's what establishes identity in the first place.

Applying an platform-scoped policy to it would be circular. It gets its own, narrower authorization check instead.


#### e) Session variables and the commit boundary. 
`SET LOCAL app.current_platform_id` is scoped to the current transaction. A commit ends that transaction, so anything that touches the database afterward on the same session, even in the same request handler, no longer has the variable set unless it gets set again. 

This happened to be a huge bug in a POST endpoint early on while testing: record created fine, platform_id present, commit happens, next read on the same session comes back empty because the RLS policy has nothing to check against anymore.

Fixed with a SQLAlchemy event listener on `after_begin`, so every new transaction on a session re-injects `platform_id` from `session.info` before anything else runs against it. 

<br>

## Alternatives Considered

#### - Application-layer filtering only. 
Rejected. 
This is the first idea that caused the problem in the first place.

#### - Separate database per tenant.
Strongest isolation, but not viable and realistic in terms of operations at current scale. 


## Consequences

#### Positive
- Cross-platform leakage is now a database-enforced invariant, not something every future operations have to independently get right.
- New endpoints don't need to remember to scope queries manually; scoping happens automatically once the session has platform context.
- `platforms` gives a real home for whatever else shows up later at the higher 'tenant' level.


#### Negative
- Query planning and initial overhead from RLS, especially as tables grow.
