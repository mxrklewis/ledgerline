# ADR 002: API Key Authentication for Secure Access

## Status 
Accepted


## Context
Up to this point, there existed no way to authenticate requests coming from external platforms integrating with the API. There needed to be a way to identify who's calling, restrict access for a single platform without affecting anyone else, and have a platform rotate credentials without downtime.

**NOTE**: the consumers here are **clients/platforms (used interchangably), not end users**. There's no login flow, no session, no "forgot password"; a client gets issued a key once and uses it machine to machine.


## Decision

### 1. API keys over JWTs

JWTs were evaluated first as the more "modern" choice, with real security
upsides ie. short-lived tokens, no database checks (a performance boost) etc. They don't fit well here, though:

- JWTs are built around "sessions" for end users, not long-lived
  machine credentials for platform integrations.
- Revocation (the biggest hurdle) - a JWT stays valid until it expires,
  requiring a database blocklist to revoke early which beats the point.
- Client-side complexity goes up (refresh flows, expiry handling) for a
  use case that doesn't need any of it.

API keys are simpler, immediately revocable, and easier to reason about
operationally. Given who's actually using this (platforms, not people),
simplicity and controllability won over JWT's "modern security" pitch.


### 2. New `api_keys` table

Auth is backed by a new `api_keys` table. (More details on its capabilities below)


### 3. Max 2 active keys per account

A single active key per account was the first option on the table because its way easier to manage, nothing to think about. 

But one key means any rotation is a hard cutover: regenerate, and the old key dies immediately, breaking the client until they update. 

Tried and tested a multi-key approach for variety (up to 2 keys per account) to align with modern standards but the complexity of rotation and revocation of "which key should be rotated/ revoked" beat its purpose.

Settled on **up to 2 keys per account** instead, specifically to support rotation: 
- issue a new one, let the client migrate, as we schedule a 24 hour expiry for the old one. Not a "two keys forever" pattern; it's a rotation window, not a feature.


### 4. Revocation and rotation implemented

**Rotation** 

Gives a way to issue a fresh credential and retire the old one
*without* an outage. Without it, refreshing a credential means an
immediate hard cutover the moment the old key dies. It is a necessary security measure and good practice which reduces blast radius

**Revocation** 

Exists for disaster management: Something went wrong *right now* and a key needs to die immediately, not on a schedule. eg.  A key leaks in a public repo, a client relationship ends, and their credentials need to be revoked etc. (all of which need rotation can't solve)


The schema supports both revoking and rotating keys. 


### 5. Prefix key format 

Keys are generated with a simple prefix (mostly to make a leaked key obvious in log dumps) followed by a random secret portion. The prefix is simple since environments (dev, prod, live) aren't features supported by ledgerline.


### 6. Hashing over Encryption

A **hash** of the key is stored, not an encrypted version. This is because, Encryption would require presence of an encryption key bringing about another security vulnerability. 

Hashing also means lookups, afterwards, can be guaranteed to be as fast as possible (O(1) time complexity). It also ensures a database compromise means nothing can be reversed back into usable keys making it the most secure option.

Plaintext exists only at the time of generation and is shown once (Users are made aware of this). 


### 7. `Authorization: Bearer` over `X-API-Key`

Given that Ledgerline is a modern app in the fast moving fintech market,`Authorization: Bearer <key>` is the convention most clients and tools already expect (popularized here by larger platforms like Stripe), works cleaner with existing HTTP tools, and keeps the header consistent if token-based auth gets added alongside this later.


## Consequences

#### Positive
- Every request from a client is now identifiable and fulfils the goal this ADR exists to solve. ie. Unauthenticated traffic is no longer possible by default.
- Access can be cut off for one client without touching anyone else.
- Revocation is immediate and simple.
- Hashing means a Database leak doesn't hand out usable keys.
- Rotation window (2 keys) avoids forcing a hard cutover on rotation while effectively keeping backend management simple.


#### Negative
- Breaks any existing client integration that isn't already sending a
  key; auth is now a hard requirement going forward.
- **Raises the onboarding bar for new clients**: there's now a step where
  they have to request a key, store it securely, and wire up the header
  correctly before they can call anything. Not a huge thing, but it's
  friction that didn't exist before.
- **No built-in expiry YET**: a key is valid indefinitely until revoked.
  Requires monitoring for stale/unused keys.
- Bearer header for a non-JWT credential is a minor semantic mismatch;
  may confuse any devs expecting a JWT.


#### Neutral
- Prefix format adds key length in exchange for log/debug readability.