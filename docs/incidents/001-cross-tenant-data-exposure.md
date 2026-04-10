# SEV-1 INCIDENT REPORT: Cross-Tenant Data Exposure

**Severity Level:** SEV-1

## 1. Executive Summary
During an audit of Ledgerline, a catastrophic tenant-isolation failure was identified. The API layer was deployed to production lacking both identity verification (AuthN) and authorization bounds (AuthZ).

Forensic analysis revealed this was not a simple gateway misconfiguration, but a fundamental flaw in the underlying data model. The legacy schema utilized a flat hierarchy lacking an platforms abstraction, rendering mathematical enforcement of multi-tenancy impossible. Consequently, the financial ledger functioned as a public, read-write database where any actor could query or manipulate cross-tenant data without credentials. Immediate remediation required a zero-downtime database migration to introduce tenant scoping, paired with a strict zero-trust API gateway lockdown.


## 2. Threat Mechanics: The Schema Vacuum
The vulnerability stemmed from a failure to translate business requirements (B2B2C account management) into a secure database schema, creating a cascading security vacuum.

- #### The Flat Schema Flaw
    The infrastructure was built around a singular accounts table. Because there was no parent platforms entity, accounts could not be logically grouped or scoped to a specific corporate client.

- #### AuthN Failure (Unscoped Identity)
    Without an platforms table to map against, the authentication service could not mint structurally valid access tokens. A token cannot assert "User X belongs to Platform Y" if Platform Y does not exist in the database.

- #### AuthZ Failure (Broken Object Level Access Control):
    Because tokens lacked platform-based scope, the API layer had no tenant ID to validate against. If a malicious actor knew or guessed the API endpoints, they could pass arbitrary Account IDs into their request payloads. The API, lacking any authorization matrix, would blindly return the financial histories of those accounts.



## 3. Root Cause Analysis (The 5 Whys)

To ensure systemic vulnerabilities of this magnitude are not repeated, the engineering team conducted a strict root cause analysis tracing the API symptom back to the architectural origin.

| Inquiry Level | Forensic Finding |
|---|---|
| 1. Why was cross-tenant data exposed? | The API gateway returned ledger data without enforcing Authorization (AuthZ) checks. |
| 2. Why were there no AuthZ checks? | The codebase lacked any programmatic mechanism to validate if the requester had permissions for the requested account. |
| 3. Why couldn't the codebase validate ownership? | The system could not verify ownership because authentication tokens did not contain tenant boundaries or platform based scopes. |
| 5. Root Cause | The data model was fundamentally flawed. The schema consisted solely of a flat accounts table. Without a defined platforms entity and a corresponding foreign key relationship (platform_id), it was structurally impossible to enforce multi-tenancy, isolate client data, or implement a secure identity matrix. |



## 4. Blast Radius & Regulatory Exposure

In a financial infrastructure environment, this architectural gap constituted an existential threat to business continuity.

- #### Total Data Compromise
    The lack of cross-platform isolation meant an attacker did not need to breach the internal network; they simply had to query the API from the public internet to extract competing platforms' financial data.

- #### Regulatory & Compliance Violations
    Operating in this state guaranteed immediate failure of SOC 2 Type II audits. Furthermore, it triggered maximum penalty tiers under GDPR for willful negligence of data protection by design, and violated strict PCI-DSS and PSD2 mandates regarding the logical isolation of financial instruments.

- #### Reputational Destruction
    Exploitation of this flat architecture would mandate public disclosure, resulting in a total loss of institutional client trust and the likely regulatory suspension of operating licenses.


## 5. Remediation Strategy Overview

*Note: Full technical implementation details are logged in [ADR-002 (API Key Authentication for Secure Access)](/docs/adr/002-authentication.md) and [ADR-003 (Authorization (Introduces Platforms))](/docs/adr/003-authorization.md)*


To permanently resolve the vulnerability without data loss, a two-stage remediation was executed:

1. #### Schema Migration
    Engineered a non-destructive database migration introducing the platforms table and establishing a one-to-many foreign key constraint (org_id) on the existing accounts table.

2. #### Zero-Trust Gateway Enforcement:
    Overhauled the token generation service to inject the validated org_id into JWT claims. The API gateway was subsequently rewritten to intercept all requests, extract the org_id from the token, and forcefully append tenant-isolation parameters (`WHERE org_id = ?`) to all downstream database queries.