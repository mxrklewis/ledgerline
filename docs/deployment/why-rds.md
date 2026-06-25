# ADR-003: Why RDS ?

## Status
Accepted

## Context
Ledgerline is a financial system. The database is the one component where a mistake is expensive, so security and compliance get the highest priority available, ahead of convenience. The question was where Postgres should live and who should be responsible for keeping it patched, backed up and locked down.

Three options were on the table:
- #### Self-hosted Postgres on a server
    Full control, but patching, backups, encryption and disk management all become owned work. Each of those is something that can be forgotten, and each one is exactly the kind of gap an audit finds. Too much to carry for the value it adds.

- #### Supabase
    Ruled out. This is a critical financial system and the work is required to sit inside the VPC. In addition, SOC 2 starts at the Team plan ($599/month plus compute)
    
- #### RDS
    Managed by AWS by default, inside the VPC, and wired into KMS, Secrets Manager and CloudWatch. AWS owns the host, the OS and engine patching. Ledgerline owns configuration, access and the data.

    RDS also sits under AWS's compliance programs (PCI DSS and SOC among them), which gives audits a head start. That covers the platform only. The configuration below is the part that remains Ledgerline's responsibility.

    For the document recording how the instance was set up, what each setting does, and why it was chosen, check out [Setting up Ledgerline RDS](/docs/adr/012-rds.md)



## RDS against the alternatives
Raw compute at the same size (2 vCPU, 4 GiB), per month:

| Option | Per month | Notes |
| --- | --- | --- |
| Self-managed Postgres on EC2 (t4g.medium) | $24.53 | Compute only. Storage, backups, patching, failover and monitoring are all separate work. |
| RDS for PostgreSQL (db.t4g.medium), Single-AZ | $47.45 | About 1.9x the EC2 price for the same hardware. |
| RDS for PostgreSQL (db.t4g.medium), Multi-AZ | $94.90 | Standby in a second AZ, billed as a second instance. |

The premium over self-hosting is about $70 a month at this size (assuming this is production and we need Multi-AZ), which sounds like alot, but that buys patching, automated backups with point-in-time recovery, encryption wiring, managed credentials and failover. A few engineer-hours a month on patching, backup checks and failover drills would outweigh the gap, and an auditor asks for evidence of each of those tasks.

Against other managed Postgres options, from published comparisons (not identical hardware, so directional):

| Option | 2 vCPU / 8 GB / 100 GB | 4 vCPU / 16 GB / 500 GB | Fit for Ledgerline |
| --- | --- | --- | --- |
| AWS RDS for PostgreSQL | $141 | \~$318 | Inside the VPC, covered by AWS compliance programs |
| Supabase | $113 | not compared | Hosted outside the VPC. SOC 2 starts at the Team plan ($599/month plus compute) and HIPAA is a paid add-on |
| Self-managed on EC2 | lowest compute cost | lowest compute cost | In the VPC, but patching, backups, failover and audit evidence all become owned work |


### What this setup costs
On top of the instance:

| Item | Rate | Expected here |
| --- | --- | --- |
| Storage (gp3) | About $0.115 per GB-month, doubled on Multi-AZ | 20 GiB (assumed minimum) is about $2.30, or $4.60 on Multi-AZ |
| Backup storage | Free up to the size of provisioned storage, billed beyond | Likely covered at 14 days of retention while the database is small. The final snapshot and manual snapshots count |
| Secrets Manager | $0.40 per secret per month, $0.05 per 10,000 API calls. Rotation for RDS is bundled | About $0.40 a month plus fetches |
| KMS | AWS-managed key: no monthly fee. Customer-managed key: $1 per key per month plus $0.03 per 10,000 requests | $0 to $1 a month |
| CloudWatch Logs | $0.50 per GB ingested, $0.03 per GB-month stored | Pennies at the logging levels chosen. Even 20 GB a month is about $10 |


### Cost levers

- **Multi-AZ doubles instance and storage.** Single-AZ for dev, Multi-AZ for production only.
- **Storage grows but never shrinks.** Starting at the minimum is the cheap and safe direction.
- **Log volume.** The 1000 ms slow-query threshold and DDL-only statement logging keep ingestion small. Connection pooling keeps `log_connections` quiet.




## Compliance

### Enforcing the patterns automatically

| Security Hub check | Status here |
| --- | --- |
| Encryption at rest on the instance | Met |
| Snapshots encrypted at rest | Met, inherited from the instance |
| Not publicly accessible | Met|
| Deletion protection on | Met |
| Logs published to CloudWatch Logs | Met |
| Automated backups enabled | Met |
| Automatic minor version upgrades | Met |
| Multi-AZ | Not met in dev (expected), required in production |
| IAM database authentication | In Progress |
| Not using the default engine port | In Progress |
| Custom administrator username | To check |


### Gaps to close

- **Encryption in transit** The database is in the VPC, so traffic does not leave the AWS network. Whether internal traffic needs encrypting depends on what data crosses it. If it carries regulated data, the ALB can re-encrypt to the targets and Redis can use TLS. If not, the decision becomes an accepted risk.

- **Log retention.** Compliance requires at least 12 months of audit log history, with the latest three months immediately available. The CloudWatch log group retention should be set to 12 months or more.

- **Individual accountability.** The managed master password is for administration. Person-level database access through IAM database authentication keeps shared credentials out and ties each session in the logs to a person. This supports SOC 2.

- **Erasure and backups** Erased data lives on in snapshots until they expire, so the 14-day retention bounds that window. Worth stating in the privacy documentation.

- **Region** Data and automated backups stay in the region the instance runs in. Pick the region with data residency in mind.