# Azure Logging Design

Last updated: 2026-12-04

Design for central logging in the `arlpsu-logarchive` subscription (f0bd3630-f59b-4595-9886-75abdd8a7cd9). LOG-01 is built and LOG-02 is built unlocked. LOG-04, LOG-05, and LOG-06 build on this doc. Items marked **Verify** were not tested. Status of each item is in `build-checklist.md`.

## Built

| Item | Value |
|---|---|
| Resource group | `rg-arlpsu-logarchive`, usgovvirginia, `CanNotDelete` lock `lock-cannotdelete-logging` |
| Workspace | `log-arlpsu`, PerGB2018 (pay-as-you-go), 90 days interactive, no daily cap |
| Workspace ID | `/subscriptions/f0bd3630-f59b-4595-9886-75abdd8a7cd9/resourceGroups/rg-arlpsu-logarchive/providers/Microsoft.OperationalInsights/workspaces/log-arlpsu` |
| Terraform | `../terraform/logging`, state key `azure-logging.tfstate`, separate from the foundation state that holds the Kion secret (IAC-08) |
| Evidence storage | `starlpsulogarchive`, GRS, versioning, account-level policy 365 days with protected appends, **Unlocked** (applied 2026-12-03, LOG-02). Lifecycle deletes at 548 days. No cool tier, append blobs cannot be tiered |
| Tags | `Application`, `Environment`, `Owner`. `Billing Code` is missing until the code is supplied |

Renamed 2026-12-02 to drop the `-prod` token (see `naming-and-tagging.md`). The resource group, workspace, action group, and alert were recreated, which lost nothing because no source sent to the workspace yet. The first apply failed with ScopeLocked because Terraform deleted the lock and its sibling resources in parallel. The lock now has `depends_on` on those resources, so it is destroyed first and created last. Verified after the second apply with `az` reads (names, workspace state, lock, action group receiver, alert scope) and a `terraform plan` with no changes. The resource group had no lock for a few minutes between the two applies. The earlier action group delivery test does not carry over to the new action group and needs a re-test.

Verified 2026-12-02 with `az` reads after the apply. The four providers (OperationalInsights, Insights, Storage, Security) are registered on the subscription.

## Decisions

### 1. One workspace

One workspace holds platform, audit, and security logs: Activity Log, Entra, and Defender. Project resource logs do not go here. If they ever do, resource-context access (decision 4) keeps projects apart without a redesign.

The name follows the naming standard (`log-arlpsu`). The legacy workspaces in `arl-hub-sub` carry a region token and are retired by LEG-01.

The resource group lock stops accidental deletion. It is not tamper protection, because any Owner can remove it. Tamper protection is decision 2.

### 2. Two copies: workspace and locked storage

- **Workspace:** the working copy. 90 days interactive, then the archive tier to 365 days total. Archived data is reached by search job or restore.
- **Storage account (LOG-02):** the evidence copy, in this subscription, fed by diagnostic settings. The container gets a locked time-based immutability policy of 365 days. A lifecycle rule moves blobs to cool after about 60 days and deletes them at 548 days. This mirrors AWS.
- **Why two:** an Owner can purge workspace data. A locked policy cannot be shortened or removed, and a container with a locked policy can only be deleted when it is empty.
- **Lock order:** build with an unlocked policy first. Lock only after the copy is verified, because locking is permanent.
- **Tested 2026-12-03 in Azure Government (throwaway account, `rg-arlpsu-logarchive-test`):**
  - Container policies with `allowProtectedAppendWrites` accept an Azure Monitor diagnostic setting. An Activity Log setting wrote `PT1H.json` as an **append blob** into a pre-created, policy-protected container, kept appending (9,410 to 35,892 bytes), and delete was refused (`BlobImmutableDueToPolicy`). Shared key access was off.
  - With the flag off, appends are refused. Overwrite and delete of block and append blobs are refused.
  - A locked 1-day policy works in Gov. After locking: shorten and delete policy fail, `allowProtectedAppendWrites` cannot change, the container cannot be deleted, and the account cannot be deleted (`AccountProtectedFromDeletion`). Appends still work.
  - **Design change:** diagnostic settings choose their own container names (`insights-activity-logs`, `insights-logs-<category>`). A container the service creates is made **without a container-level policy**.
  - **Account-level version WORM also tested 2026-12-03 and works** (account with versioning and an account-level policy, unlocked then locked at 1 day): the service auto-created `insights-activity-logs`, the blob inherited protection (delete refused, `BlobImmutableDueToPolicy`), appends kept working (9,410 to 45,666 bytes), and after locking the policy cannot be shortened, `allowProtectedAppendWrites` cannot change, and the account cannot be deleted. This covers containers nobody planned for. Costs: versioning on, set at account creation, incompatible with point-in-time restore, no blob inventory policy, and retention counts from blob creation rather than last append (hourly blobs, so under 1 hour of difference). Not verified: the `azurerm` arguments and whether Terraform can lock it.
- **Still open:** whether subscription cancellation and the 90-day auto-delete destroy locked data. Microsoft's cancel page says storage goes read-only and data is purged after 30 to 90 days, and does not mention immutable data. Ask Microsoft in writing. Do not call this equal to S3 Object Lock COMPLIANCE until answered. Another gap: an Owner can still stop the feed by editing diagnostic settings.

### 3. Retention (LOG-06): 365 days

- NIST 800-171 3.3.1 and CMMC set no number. They require audit records retained as needed to monitor and investigate.
- The number comes from three things: parity with AWS (365 days locked), sponsor contract terms (not checked), and investigation dwell time.
- 365 days is the floor. Raise it if a contract says longer.
- DFARS 7012 preservation of 90 days after an incident is from memory. **Verify.**
- Total retention (archive tier) is a per-table setting and is not in the LOG-01 Terraform. It is set under LOG-06.

### 4. Access

- Projects get no role on the workspace or the storage account.
- Access to the workspace uses the default mode, "Use resource or workspace permissions". A project user with resource-level rights sees only that resource's data. Platform readers get workspace-level read.
- Readers: `AZ-ARLPSULogArchive-LogAnalyticsReader` and `AZ-ARLPSULogArchive-StorageBlobDataReader`. Neither group exists yet.
- Standing delete: none for admins. Owner is eligible through PIM only. An Owner can still purge the workspace, so the storage copy is the evidence.
- Splunk and Cortex: direct role assignments (machine identities). LOG-03 chooses the mechanism. Log Analytics Reader on the workspace is the floor. Storage reads need their own role.

### 5. Ingestion paths

| Path | Needs from the workspace |
|---|---|
| LOG-04 Entra | One tenant setting `diag-entra-log-arlpsu` (decided 2026-12-03), sending to the workspace and `starlpsulogarchive`. 12 categories: sign-in, audit, non-interactive, service principal, managed identity, provisioning, the four user and service principal risk categories, and `RiskyAgents` and `AgentRiskEvents`. Then remove the two settings that point at `arl-hub-sub`. Code is `../terraform/logging/entra-diagnostics.tf`. Skipped on purpose: `MicrosoftGraphActivityLogs` (high volume), `ADFSSignInLogs`, `MicrosoftServicePrincipalSignInLogs` |
| LOG-05 Activity Log (POL-10) | The workspace ID as a policy parameter. One setting per subscription, because a management group setting misses events with no `hierarchy` property. Overlap causes duplicates. The DINE managed identity needs write rights on the workspace |
| DEF continuous export | The workspace ID. Continuous export is GA in Azure Government |

No data collection rule is needed. Create one only for agent-based VM logs.

Current Entra settings (read 2026-12-02): `arlpsu-auditlogs` sends `AuditLogs` to `log-shared-prod-usgovvirginia`. `arlpsu-send-auditlogs-to-log-arlpsu` sends `AuditLogs` and `SignInLogs` to `log-arlpsu-prod-usgovvirginia`. Both are in `arl-hub-sub`. `AuditLogs` is duplicated. No other categories are collected. Volume read 2026-12-03 from the legacy workspaces over 30 days: `AuditLogs` 0.60 GB, `SigninLogs` 0.18 GB (the legacy workspace also ingests `OfficeActivity` at 6.8 GB). Non-interactive and service principal sign-ins are not measured yet.

**Gap:** a tenant diagnostic setting is not a subscription resource. The deleted-setting alert in `arlpsu-logarchive` does not see changes to `diag-entra-log-arlpsu`. The only trace is the Entra `AuditLogs` table. The alert belongs in LOG-07. Legacy workspace history is not migrated and goes away at LEG-01.

#### LOG-04 build record (2026-12-03 to 2026-12-04, done)

**Built.** `../terraform/logging/entra-diagnostics.tf` creates `diag-entra-log-arlpsu` (applied, `plan` clean). Categories come from `entra_diagnostics.categories` in the logging config (`arlpsu.config.json`, `config.example.json`, read in `locals.tf`). 12 categories: `SignInLogs`, `AuditLogs`, `NonInteractiveUserSignInLogs`, `ServicePrincipalSignInLogs`, `ManagedIdentitySignInLogs`, `ProvisioningLogs`, `RiskyUsers`, `UserRiskEvents`, `RiskyServicePrincipals`, `ServicePrincipalRiskEvents`, `RiskyAgents`, `AgentRiskEvents`. Destinations: `log-arlpsu` and `starlpsulogarchive`. No `retention_policy` block, because the provider marks it deprecated for new Entra settings.

**Decisions (John, 2026-12-03).**
- Add the four risk categories and `RiskyAgents` and `AgentRiskEvents`. The two agent categories are my guess at AI agent identity risk logs (Entra Agent ID), not read from Microsoft docs. They have no data yet.
- Skip `MicrosoftGraphActivityLogs` (high volume), `ADFSSignInLogs` (AD FS use not confirmed), and `MicrosoftServicePrincipalSignInLogs` (about 800 rows in 25 minutes, no use for it).
- The silent-source query alert stays in LOG-07.
- Legacy workspace history is not migrated.

**Verified live.**
- Setting read back with `az rest` (API 2017-04-01): 12 categories, workspace and storage set, `MicrosoftServicePrincipalSignInLogs` off, `terraform plan` no changes (2026-12-03 23:56 UTC).
- Workspace `log-arlpsu` receives `SigninLogs`, `AuditLogs`, `AADNonInteractiveUserSignInLogs`, `AADServicePrincipalSignInLogs`, `AADManagedIdentitySignInLogs`, and `AADProvisioningLogs` (checked 00:33 UTC 2026-12-04, rows still arriving).
- `starlpsulogarchive` has six containers: `insights-logs-auditlogs`, `-managedidentitysigninlogs`, `-noninteractiveusersigninlogs`, `-provisioninglogs`, `-serviceprincipalsigninlogs`, `-signinlogs` (seen 11:48 UTC 2026-12-04). The risk categories have no containers, which fits having no events.
- Licensing: the tenant has `AAD_PREMIUM_P2` through `SPE_E5_USGOV_GCCHIGH` and `IDENTITY_THREAT_PROTECTION_USGOV_GCCHIGH`.
- Providers on `arlpsu-logarchive`: Insights, OperationalInsights, Storage, and Security registered. `microsoft.aadiam` is not registered on either subscription, and the legacy setting works anyway.
- The storage account is open to Azure services (`bypass: AzureServices`, default Allow), shared key off, unlocked WORM policy at 365 days with protected appends.
- Normal latency in this tenant, from the legacy workspace: sign-in rows land in about 1 to 2 minutes.

**Not verified.**
- Risk and agent categories returning data once events exist.
- Volume of non-interactive and service principal logs: about 1,200 non-interactive rows in 10 minutes was seen on 2026-12-03, so cost needs a real look (decision 6).
- Security Administrator as a sufficient role. Global Administrator was the one used.
- Why the first setting delivered nothing (see below).

**Findings.**
- Writing a tenant diagnostic setting is an Azure RBAC action, `Microsoft.AADIAM/diagnosticSettings/write`. With Global Administrator active in PIM it needed a fresh `az` token: the first apply returned 403 because the token's `wids` claim predated the activation and lacked Global Administrator (`62e90394-69f5-4237-9190-012177145e10`). `az logout && az login` fixed it. No root User Access Administrator elevation was needed. The Graph role lookup showed Global Administrator before ARM did, so do not trust Graph as proof of ARM access.
- Reads of tenant diagnostic settings work with Security Reader.
- Azure refuses the same category to the same workspace from two settings (409 Conflict), so side-by-side tests are impossible. Entra allows five settings per tenant.
- In the provider, changing `storage_account_id` forces a replacement. The destroy took about 1 minute.
- The first setting delivered nothing to the workspace for over an hour, and the same happened with a workspace-only copy. Data started within 2 minutes of a portal edit and Save (about 23:21 UTC), with the body structurally identical to Terraform's. Cause unproven: either the save nudged delivery or a late first delivery ended by chance.
- A Terraform in-place update (removing `MicrosoftServicePrincipalSignInLogs`) reported success and a clean plan while the live setting still had the category on. Unticking it in the portal fixed it. After any Terraform change to this setting, read the live state with `az rest`.
- Storage containers took more than 43 minutes to appear, and existed by the next morning.
- `az monitor log-analytics query` needs an extension that is not installed. Query through `https://api.loganalytics.us/v1/workspaces/<customerId>/query` with `az rest --resource https://api.loganalytics.us`. The new workspace's customer ID is `7074829f-499c-4bfe-9534-96c2960346aa`, and the legacy `log-arlpsu-prod-usgovvirginia` is `0b9b0e19-f7a6-4d45-b7a4-8fbe7b0ada65`.
- **`az storage blob show` and `az storage blob list` do not show a blob's immutability policy.** Both returned `immutabilityPolicy: null` for blobs that have an unlocked policy. A raw HEAD shows it in the `x-ms-immutability-policy-mode` and `x-ms-immutability-policy-until-date` headers: `az rest --method head --resource https://storage.azure.com --url "<blob URL>" --headers "x-ms-version=2023-11-03" --verbose`, then read the response headers (needs Storage Blob Data Reader). Check container-level state through ARM (`.../blobServices/default/containers?api-version=2023-05-01`, `immutableStorageWithVersioning`). A null from the CLI is not evidence of no WORM, and a policy header is not evidence of enforcement (an overwrite or delete attempt is the only test, not run here).
- Blob listing with `--auth-mode login` failed with a permissions error for the first minute or so after the role assignment (RBAC propagation) and then worked.
- The `CanNotDelete` lock on `rg-arlpsu-logarchive` also blocks deleting role assignments on child resources (`ScopeLocked`). Reader assignments on the archive can be added but not removed without lifting the lock, which matters for LOG-03.
- Volume from the legacy workspaces over 30 days: `AuditLogs` 0.60 GB, `SigninLogs` 0.18 GB.

**Closed 2026-12-04 (verified live).**
- John assigned `Storage Blob Data Reader` to himself on `starlpsulogarchive` (assignment `7f491796-c3e1-4651-8ff8-7247cc30ac1b`). Each of the six containers holds 21 to 24 hourly append blobs. The CLI shows `immutabilityPolicy: null` for them, but a raw HEAD returns `x-ms-immutability-policy-mode: unlocked` with an until-date of 2027-12-04, and all six containers report version-level immutability enabled. Enforcement was not tested with an overwrite or delete.
- Interactive `SigninLogs`, new vs legacy workspace: identical from 01:01 UTC 2026-12-04 (57 rows each). Over the whole window since 23:30 UTC 2026-12-03 it is 70 vs 78, and the 6 missing Ids all fall between 23:42 and 01:00 UTC, in the unstable first delivery. Those rows stay in the legacy workspace until LEG-01. The `h=13` blob for 2026-12-03 has a creation time of 01:11 UTC 2026-12-04, unexplained and harmless so far.
- `arlpsu-auditlogs` and `arlpsu-send-auditlogs-to-log-arlpsu` are deleted (John ran each). The live list shows only `diag-entra-log-arlpsu` (12 categories) and `terraform plan` reports no changes.

**Open items.**
1. John's reader assignment on `starlpsulogarchive` (`7f491796-c3e1-4651-8ff8-7247cc30ac1b`) could not be deleted: the `CanNotDelete` lock on `rg-arlpsu-logarchive` blocks role assignment deletes (`ScopeLocked`, 2026-12-04). It is read-only and scoped to the account, so it stays until LOG-03 decides who reads the archive. Removing it needs the lock lifted and restored, which John did not approve.
2. Set the silent-source and tenant-setting-change alerts in LOG-07.
3. Ask Microsoft why a new Entra setting stalls, if it recurs. Check live state after any Terraform change.
4. LOG-02 stays unlocked until LOG-05 verifies too. IAM-11 (break-glass sign-in alert) can now build on `SigninLogs`.
5. Cost: read non-interactive and service principal volume over a week, then fill in decision 6.

### 6. Cost

- Pay-as-you-go. Commitment tiers start at 100 GB/day. **Verify** volume first: query `Usage` on the legacy workspaces.
- No daily cap. A cap drops security logs when it trips. The volume alert in decision 7 covers spikes.
- **Not verified:** Government pricing. The pricing page showed no prices. Read the US Gov Virginia rates in the Azure pricing calculator for ingestion, retention beyond 90 days, archive, and blob storage (cool, GRS), then fill them in here.
- Who pays: open. Needs a Billing Code.

### 7. Monitoring the monitor

Per `../../docs/monitoring-standards.md`, a source that stops sending is a failure.

- A scheduled query alert in the workspace compares the newest `TimeGenerated` per expected source against a threshold: `AzureActivity` per subscription, `SigninLogs`, `AuditLogs`, and Defender alerts. The source list is explicit, so a source that never sends also fails.
- An Activity Log alert on diagnostic setting changes and deletions.
- A Resource Health alert on the workspace itself, because an alert inside the workspace cannot catch the workspace failing.
- Delivery: action group `ag-arlpsu-logging` to `azure@arl.psu.edu` (IT-232993, created 2026-12-02 as a cloud-only shared mailbox in Exchange Online, unlike `aws@`, which syncs from on-prem AD). John confirmed the mailbox settings. The address is `alerts.email` in the logging config.
- **Sequencing:** the silent-source query alert is not built yet. Nothing sends to the workspace, so it would fire on creation. Build it with LOG-04 and LOG-05, adding each source as it starts sending.
- Built in `../terraform/logging/alerts.tf` (applied and verified live 2026-12-02 with `az` reads: both enabled, the receiver is `azure@arl.psu.edu`, the alert scope is the subscription): the action group, and an Activity Log alert on diagnostic setting deletion in `arlpsu-logarchive`. Email delivery confirmed by John 2026-12-02 (action group test and an outside message both arrived at `azure@`). Settings on other scopes (the tenant, `mg-arlpsu`, other subscriptions) need their own alerts under LOG-04 and LOG-05.
- **Verify** that scheduled query alerts v2 work in Azure Government. Send a real test notification (portal, Test action group) before any alert goes live.

## AWS comparison (read 2026-12-02, account 233818600262)

The AWS side differs from what earlier notes said.

- `arl-compliance-BaselineCloudTrail` is not an organization trail. It is multi-region with log file validation and no KMS. Whether member accounts deliver to it is unconfirmed (see `../../aws/govcloud/docs/centralized-ses-email-sending.md`, open items 8 and 15).
- Object Lock COMPLIANCE at 365 days is the default on 6 of 7 central buckets. The config bucket has Object Lock enabled with no default retention.
- A lifecycle rule moves objects to STANDARD_IA at 60 days and expires them at 548 days. Real retention is 365 days locked and 548 total.
- Splunk uses `ARL-Splunk-LogRetrievalRole` and `ARL-Splunk-CrossAccountRole` (trusting `ITS-SplunkHF-InstanceRole` in 890884507059). Cortex uses `ARL-CortexRols` (trusting account 685269782068 with an ExternalId) and `ARL-CortexCloudTrailPolicy`. There is no `ARL-Logging-SplunkAccess` role.
- Neither is read-only. Both consume SQS queues and need `sqs:DeleteMessage`. Cortex reads from `Splunk-SQS-CloudTrailLogs`, the same queue Splunk uses, so the two compete for messages. **Verify.**
- Splunk's queue list: 7 queues plus 7 DLQs (CloudTrail, Config, ELB, NAT flow, Route53, S3, VPC flow).

## Open items

- IT-232993: `azure@arl.psu.edu` exists (John confirmed the settings). FullAccess for jbt8 and mfw113 for now. Move to a group later. Delivery tested 2026-12-02: the action group test and an outside message both arrived.
- `aws@arl.psu.edu` has four stale FullAccess grants (crk5070, nag3, ath10, baj10). Confirm they are gone from the directory and remove them (separate ticket).
- `Billing Code` tag on the resource group and workspace.
- Gov pricing and measured ingestion volume.
- Locked data on subscription cancellation (Microsoft answer needed). The append question is answered, see decision 2.
- Cortex and Splunk sharing one SQS queue.
- Defender security contact and billing contacts could point at `azure@`. Where each is set today was not checked.
