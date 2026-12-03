# Azure Logging Design

Last updated: 2026-12-03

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
| LOG-04 Entra | The workspace ID. Add the non-interactive, service principal, managed identity, and provisioning categories to what is collected today. Then remove the two settings that point at `arl-hub-sub` |
| LOG-05 Activity Log (POL-10) | The workspace ID as a policy parameter. One setting per subscription, because a management group setting misses events with no `hierarchy` property. Overlap causes duplicates. The DINE managed identity needs write rights on the workspace |
| DEF continuous export | The workspace ID. Continuous export is GA in Azure Government |

No data collection rule is needed. Create one only for agent-based VM logs.

Current Entra settings (read 2026-12-02): `arlpsu-auditlogs` sends `AuditLogs` to `log-shared-prod-usgovvirginia`. `arlpsu-send-auditlogs-to-log-arlpsu` sends `AuditLogs` and `SignInLogs` to `log-arlpsu-prod-usgovvirginia`. Both are in `arl-hub-sub`. `AuditLogs` is duplicated. No other categories are collected.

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
