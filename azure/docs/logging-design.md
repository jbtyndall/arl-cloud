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
| LOG-05 Activity Log (POL-10) | Decided 2026-12-04: a custom DINE definition (the built-in 2465583e supports a workspace only, so it would skip the evidence copy), built in the main root. The workspace ID as a policy parameter. One setting per subscription, because a management group setting misses events with no `hierarchy` property. Overlap causes duplicates. The DINE managed identity needs write rights on the workspace |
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
4. LOG-02 stays unlocked until LOG-05 verifies too. IAM-11 (break-glass sign-in alert) can now build on `SigninLogs`. It is done as of 2026-12-05.
5. Cost: read non-interactive and service principal volume over a week, then fill in decision 6.

#### LOG-05 build record (2026-12-04, done, verified live)

**Decisions (John, 2026-12-04).** Custom DeployIfNotExists definition instead of the built-in, because the built-in (`2465583e-4e78-4c15-b6be-a36cbc7c8b0f`, verified present in Azure Government) sends to a workspace only and decision 2 needs the storage copy. Terraform lives in the main root `../terraform` (policy at `mg-arlpsu` is tenant level), not in `../terraform/logging`.

**Built (not applied).** `../terraform/activity-log-policy.tf`: definition `dine-activity-log-central` at `mg-arlpsu`, assignment `dine-activity-log` with a system-assigned identity, `Monitoring Contributor` for that identity at `mg-arlpsu`, and `Log Analytics Contributor` on `log-arlpsu`. Settings are in the `activity_log_policy` config block (`arlpsu.config.json`, `config.example.json`). The setting on each subscription is named `diag-activity-log-arlpsu`, with the 8 categories the built-in uses (`Administrative`, `Security`, `ServiceHealth`, `Alert`, `Recommendation`, `Policy`, `Autoscale`, `ResourceHealth`). `terraform validate` passes and `plan` shows 4 to add, 0 to change, 0 to destroy.

**Applied and remediated (2026-12-04, John ran each step).**
- First apply: 4 resources. The first remediation (`rem-activity-log-1`) found nothing because policy had not evaluated the subscriptions yet. Three subscriptions then failed to scan with `SubscriptionNotRegistered`: `Microsoft.PolicyInsights` was not registered on `arl-its`, `arlpsu-network`, or `arlpsu-cloudops` (nor was `Microsoft.Insights`). John registered both on all three, then triggered `az policy state trigger-scan`. A remediation task only sees subscriptions already evaluated as non-compliant.
- `rem-activity-log-2` failed on both evaluated subscriptions with `LinkedAuthorizationFailed`: the policy identity lacked `Microsoft.Storage/storageAccounts/listkeys/action` on `starlpsulogarchive`. Azure checks it for the destination account even though shared key access is off. Fixed with a custom role holding only that action (`ARL-LogArchive-DiagnosticWriter`, assignable at the account) and an assignment for the policy identity, both in Terraform (2 more resources, 6 in total). The built-ins with `listKeys` were too broad: Storage Account Contributor can change the evidence account.
- `rem-activity-log-3`: 5 of 5 deployments succeeded. Live read of each subscription shows `diag-activity-log-arlpsu` with 8 categories, workspace and storage. The legacy `terraformDiagnostics` setting on `arl-hub-sub` coexists with it.
- Management group `policy state list` returned nothing while the subscription-level queries worked. Use the subscription scope when checking compliance.
- The resource group lock blocks deleting these role assignments and the custom role later.

**Delivery check (2026-12-04, read live).**
- `terraform plan` in `azure/terraform` reports no changes.
- At 16:01 UTC (11:01 EST), 39 minutes after the settings were created, `AzureActivity` had 1 row each for `arlpsu-cloudops` and `arl-its` (both at 15:22 UTC) and nothing for `arl-hub-sub`, `arlpsu-network`, or `arlpsu-logarchive`. The container `insights-activity-logs` existed with 2 blobs (`arlpsu-cloudops`, `arl-its`). The three silent subscriptions each had 17 to 24 Activity Log events in the same window, including the `diagnosticSettings/write` and the DINE `Succeeded`, so the silence was not a lack of events.
- At 16:21 UTC (11:21 EST) the container had blobs for all five subscriptions, created between 16:10 and 16:16 UTC (about 50 to 55 minutes after the settings). No one touched any setting before then, and John ran no `az rest` PUT, so storage delivery starts on its own.
- **Portal save on `arl-hub-sub` (16:20 UTC, 11:20 EST).** John saved the setting twice in the portal (untick `ResourceHealth`, save, re-tick, save). He meant to do it on `arlpsu-logarchive`, but the Activity Log shows both writes (`diagnosticSettings/write`, 16:20:42 and 16:20:47 UTC) on `arl-hub-sub`, and `arlpsu-logarchive` has no events after 16:00 UTC. Read back live afterward, `arl-hub-sub` has all 8 categories, the workspace, and the archive account (two INFO writes, no net change). This was wrongly recorded earlier as an untouched control.
- **The workspace started delivering for `arl-hub-sub` at the moment of that save.** Its first `AzureActivity` row is the 16:20:42 UTC write itself, and it had 6 rows by 16:30 UTC. Before the save it had none, 58 minutes after the setting was created. This matches the Entra stall (data within minutes of a portal edit and Save). One subscription is not proof, but the timing is exact.
- At 17:01 UTC (12:01 EST) `arlpsu-network` and `arlpsu-logarchive` (never touched) still have no rows, and `arlpsu-cloudops` and `arl-its` (never touched) are stuck at 1 row each, from 15:22 UTC.

**Result (2026-12-04, 12:46 EST, 17:46 UTC): all five subscriptions have rows in `log-arlpsu`.**
- Writes made to the setting to start workspace delivery (each an identical write, no net change; all INFO): `arl-hub-sub` portal save twice at 16:20 UTC (11:20 EST); `arlpsu-network` identical `az rest` PUT at 17:04 UTC; `arlpsu-logarchive` portal save twice at 17:20 UTC; `arlpsu-cloudops` PUT at 17:23 UTC; `arl-its` PUT at about 17:23 UTC. The PUT is the same URL, API version `2021-05-01-preview`, and body as the live setting.
- Rows now: `arl-hub-sub` 6, `arlpsu-logarchive` 4, `arl-its` 3, `arlpsu-cloudops` 3, `arlpsu-network` 2. Most rows are the write events themselves. `arl-hub-sub` also has a later, unrelated event (16:30 UTC, `LISTACCOUNTSAS`), which shows delivery continues after the nudge.
- `arlpsu-network` showed no rows 90 seconds after its PUT and had rows by 17:21 UTC, so ingestion lag after the write is somewhere between 1.5 and 17 minutes. It was not narrowed further.
- Events before the write are not backfilled. The workspace holds nothing from before each subscription's write. Those earlier events exist only in the archive blobs.
- `terraform plan` was clean at 16:01 UTC. The writes above touched only the policy-deployed settings, which Terraform does not manage, so it was not rerun.

**Findings (stall, 2026-12-04).**
- The policy-deployed setting delivered to storage on its own about 50 to 55 minutes after creation, on all five subscriptions. It delivered to the workspace on none of them until something wrote to the setting. A portal save and an identical `az rest` PUT both worked. This matches the Entra stall in the LOG-04 findings.
- The policy only creates the setting. It does not know whether data flows. Every new subscription that gets the setting from `dine-activity-log` may sit silent in the workspace until it is written to. This needs the silent-source alert in LOG-07, and KION-02 should include the write (with the provider registrations) when it onboards a subscription.
- The portal's Subscription dropdown on Export Activity Logs may not match the subscription that was meant. John's first save went to `arl-hub-sub`. Check the Activity Log for the `diagnosticSettings/write` event to confirm which subscription was changed.
- Cause is still unproven. Worth asking Microsoft, together with the Entra case.

**Findings (2026-12-04).**
- The built-in Activity Log policy (`2465583e-4e78-4c15-b6be-a36cbc7c8b0f`) sends to a workspace only, so the evidence copy needed a custom definition.
- Azure checks `Microsoft.Storage/storageAccounts/listkeys/action` for whoever writes a diagnostic setting to a storage account, even with shared key access off. A policy identity needs it on the account. Plan for it with every policy that writes to the archive.
- DINE remediation only sees subscriptions policy has already evaluated as non-compliant, and a new assignment takes time to evaluate. Trigger `az policy state trigger-scan --subscription <id> --no-wait` first. It fails with `SubscriptionNotRegistered` if `Microsoft.PolicyInsights` is missing.
- `Microsoft.Insights` and `Microsoft.PolicyInsights` were not registered on three of the five subscriptions. Every new subscription starts the same way, so KION-02 must check them.
- Remediation task names cannot be reused. Use `rem-activity-log-<n>`.
- `az policy state list --management-group` returned nothing while the same query per subscription worked.
- The `diagnosticSettingsCategories` endpoint rejects a subscription scope in Gov. The category list is copied from the built-in, and the successful deployments show it was accepted.

#### LOG-07 build record (2026-12-04, in progress, verified live where stated)

**Management group gap (tested, confirmed).**
- At 18:06 UTC John created a `DoNotEnforce` policy assignment `test-log07-mg-activity` at `mg-arlpsu`. It appears in the management group's Activity Log (API `2017-03-01-preview` on `/providers/Microsoft.Management/managementGroups/mg-arlpsu/providers/microsoft.insights/eventtypes/management/values`). It never reached `AzureActivity` in over 70 minutes, while subscription events from the same hours did. The subscription settings do not carry management group scope events.
- Built `../terraform/activity-log-mg-setting.tf` (main root, `azapi`, type `Microsoft.Insights/diagnosticSettings@2021-05-01-preview`): setting `diag-mg-activity-log-arlpsu` on `mg-arlpsu`, categories `Administrative` and `Policy`, workspace and `starlpsulogarchive` (the same destinations as the policy). The `diagnosticSettingsCategories` call returns `BadRequest` on a management group, so the two categories were tried and Azure accepted them. Others may exist. Config: `management_group_diagnostics` in `arlpsu.config.json`.
- Applied 20:22 UTC after a 403 (PIM Owner had lapsed, see below). Read back live and `terraform plan` clean.
- **The same stall happened.** Nothing reached the workspace in 27 minutes. An identical `az rest` PUT at 20:57 UTC (no net change) was followed by rows within about 10 minutes: the write itself (`MICROSOFT.INSIGHTS/DIAGNOSTICSETTINGS/WRITE`, Start and Success) is in `AzureActivity`. Events from before the nudge (the PIM activation at 20:19, the setting creation at 20:22, the test assignment delete at 20:24) are not backfilled in the workspace. **Storage delivered on its own.** Two append blobs under `insights-activity-logs/resourceId=/TENANTS/<tenant id>/MANAGEMENTGROUPS/MG-ARLPSU/` appeared 4 and 6 minutes after the setting was created (20:26 and 20:28 UTC, `h=20` and `h=19`), before the nudge, so storage did not stall. They hold subscription events that carry the management group in their hierarchy (`STORAGEACCOUNTS/LISTKEYS/ACTION` at 19:24 and 20:21 UTC, `SCHEDULEDQUERYRULES/WRITE` at 19:25 UTC, all from `arlpsu-logarchive`), including events from before the setting existed, plus the nudge write at 20:57 UTC. **They do not hold the management group scope events from before the nudge** (the PIM activation at 20:19, the setting's own creation at 20:22, the test assignment delete at 20:24). Only events after the nudge show up at management group scope, in the blob and in the workspace.
- **Management group rows look different.** `SubscriptionId` and `ResourceId` are empty. `Hierarchy` is `<tenant id>/mg-arlpsu`, `Authorization_d.scope` and `Properties_d.entity` hold the full scope (for example `/providers/Microsoft.Management/managementGroups/mg-arlpsu/providers/Microsoft.Insights/diagnosticSettings/diag-mg-activity-log-arlpsu`), and `Caller` is the user. An alert on assignment changes at `mg-arlpsu` must match on those fields and on `OperationNameValue` (`MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE` and `/DELETE`, `POLICYASSIGNMENTS/WRITE` and `/DELETE`, plus exemptions), not on `SubscriptionId`. `Hierarchy` for subscription events also contains `mg-arlpsu`, so match the scope, not the hierarchy, or use the empty `SubscriptionId`.
- **Duplicates are real but small so far.** The management group blobs hold subscription events, as listed above. In the workspace one `LISTKEYS` event appears twice in the 20:00 UTC hour (3 rows, 2 distinct `EventDataId`), none in the 19:00 hour, and none in the rows since 20:50 UTC (2 rows, both management group events). The duplicate rate was not measured further. Alerts on management group changes should match on the scope and the operation, and alert once per `EventDataId` if counting.
- **Second delivery test (21:13 to 21:30 UTC): delivery is incomplete.** John created and deleted `test-log07-mg-activity-2` after the nudge. Every event below appears in the `mg-arlpsu` Activity Log as `Administrative`, with the same hierarchy. Only two reached `AzureActivity` and the `MG-ARLPSU` blob, both after the 20:57 nudge:

  | Time (UTC) | Event | In workspace and blob |
  |---|---|---|
  | 19:47 | `roleAssignments/delete` (before the setting existed) | No |
  | 20:19 | PIM activation (`roleAssignmentScheduleRequests` and `roleAssignments/write`) | No |
  | 20:22 | `diagnosticSettings/write` (the setting's creation) | No |
  | 20:24 | `policyAssignments/delete` (test assignment 1) | No |
  | 20:57 | `diagnosticSettings/write` (the nudge) | Yes |
  | 21:13 | `policyAssignments/write` (test assignment 2) | **No** (still absent at 21:33 UTC, 20 minutes later) |
  | 21:15 | `policyAssignments/delete` (test assignment 2) | Yes, within about 10 minutes |

  The workspace and the blob miss the same events, so the loss is at the source, not in either destination. Not explained. Possibilities: late delivery or the management group export dropping some events. The 21:13 write was still absent at 21:33 UTC, longer than the 10 minutes the 21:15 delete took, so treat it as lost until Microsoft says otherwise. **Do not build alerts on role and policy assignment changes at `mg-arlpsu` until this is explained**, because a real change could be missed.
- The test assignments `test-log07-mg-activity` (deleted 20:24 UTC) and `test-log07-mg-activity-2` (deleted 21:15 UTC) are gone. Only `dine-activity-log` remains at `mg-arlpsu`.
- **Microsoft support case to file** (one case, two problems). (1) A new diagnostic setting delivered to storage but not to the Log Analytics workspace until an identical write: the Entra tenant setting (LOG-04), the policy-deployed subscription settings (LOG-05), and the management group setting (LOG-07). (2) The management group setting delivered only 2 of 7 management group scope events (table above), the same events missing from both destinations. Include the setting IDs, the timestamps above, the API version `2021-05-01-preview`, and that this is Azure Government `usgovvirginia`. Not filed yet. Microsoft Learn says delivery should start within 90 minutes and to contact support after 24 hours without data.
- **Decisions (John, 2026-12-04).** LOG-02 stays unlocked (do not lock anything). Per-subscription deleted-setting alerts are dropped. No more manual testing of management group delivery until Microsoft responds, to avoid spending more time on it.

**Silent-source alerts (built, verified live).**
- `../terraform/logging/silent-source-alert.tf`: `alert-logging-silent-activity-log` (window `P2D`, five subscriptions listed in `alerts.monitored_subscriptions`) and `alert-logging-silent-entra` (window `P1D`, `SigninLogs` and `AuditLogs`). Scheduled query rules v2 work in Azure Government. Each query left-joins an explicit list, so a source that never sent still fires.
- The provider accepts only fixed windows, with `P2D` as the maximum (`PT1M` through `PT6H`, `P1D`, `P2D`). The thresholds are therefore 1 and 2 days, set in days in the config (`silent_source_activity_log_days`, `silent_source_entra_days`).
- Test: a fake source `test-never-sends` (variable `silent_source_test_name`, default empty) fired at 18:19:09 UTC and the email reached `azure@`. John removed it with a second apply (19:24 UTC).
- The Entra alert stayed Fired for about 2 hours after the fake source was removed (still Fired at 21:05 UTC, Resolved by 21:30 UTC) although the rule's query returned nothing from 19:24 UTC. A dimension-based alert resolves slowly. Expect a late "Resolved" notification after any fix, and do not treat Fired as proof the source is still silent: run the rule's query first.
- Weekend risk: 1 day for `AuditLogs` and 2 days for a quiet subscription can trip over a weekend. Tune from real gaps after a week.

**Dropped: per-subscription deleted-setting alerts.**
- Azure rejects an Activity Log alert whose scopes span subscriptions (`ScopeIsInvalid`: "The resources in the scope must be in the same subscription as the rule", 2026-12-04). The alert on `arlpsu-logarchive` stays. Covering the other subscriptions needs one alert in each, best deployed by a DeployIfNotExists policy (an external review says the central action group may be shared across subscriptions, untested here). The silent-source alert is the backstop, up to 2 days late. Recorded as a follow-up.
- A second follow-up: test Azure Policy `denyAction` on `Microsoft.Insights/diagnosticSettings` deletes, the closest thing to the AWS `ProtectLogging` SCP. It does not stop a PUT or a parent delete. Locks do not cover the Entra tenant setting.

**Operational findings.**
- PIM Owner on `mg-arlpsu` lapsed between 18:06 and 20:16 UTC. A write to the management group setting returned `AuthorizationFailed` for `Microsoft.Insights/diagnosticSettings/write`. Reading active assignments (`roleAssignmentScheduleInstances` with `asTarget()`) showed only the standing User Access Administrator. Activate `AZ-ARLPSU-Owner` before any write.
- Three settings in a row (Entra, subscriptions, management group) needed a second write to start workspace delivery. Worth raising with Microsoft.

**IAM-11 record (break-glass sign-in alert), built 2026-12-04, done and verified 2026-12-05.**
- Alert `alert-logging-breakglass-signin` (`../terraform/logging/breakglass-alert.tf`): scheduled query v2, severity 0 (Microsoft's sample uses 0 - Critical), every 5 minutes over a 30-minute window, mail through `ag-arlpsu-logging`, repeat mail muted for 30 minutes, split by a `UserPrincipalName` dimension so each account alerts on its own and the alert carries the account name. The description is deliberately one sentence ("There was sign-in activity on the break-glass account."). Deployed text never names checklist IDs or repo paths, so the repo paths were also removed from the descriptions of the other three alerts. The `CanNotDelete` lock note on `rg-arlpsu-logarchive` still names this repo, because changing a lock's notes forces Terraform to replace the lock. Verified: the email shows `UserPrincipalName` and the account name as a dimension row, next to a link to the query results. The description is "There was sign-in activity on the break-glass account." Not tested: a real `admin@` sign-in, and the Sev0 label in the email. It queries `SigninLogs` and `AADNonInteractiveUserSignInLogs` for the listed user object IDs, any result code, so failed attempts alert too.
- Accounts come from `alerts.breakglass_account_object_ids` in the logging config. Today: `admin@arlpsu.onmicrosoft.us` (`5491b90a-d7ea-468d-a83e-dd8d8fbe7bee`). The second account (IAM-11b) is one more entry.
- Live check before building: the account is enabled, it has no rows in `SigninLogs` in 30 days, and it is excluded by object ID in five Conditional Access policies (not by group). ARLPSU-All-Block Legacy Auth does not exclude it.
- Test without the safe: apply with `-var breakglass_test_object_id=<ss.jbt8 object ID>`, sign in, confirm mail at `azure@`, then re-apply without the variable. The variable is test only.
- `terraform plan` also shows whitespace-only drift on both silent-source alerts. Not caused by IAM-11. Apply IAM-11 with `-target` until that is sorted.

**Next step (resume here).** LOG-05 and POL-10 are Done. LOG-07 is in progress. Open: (1) done: `diag-mg-activity-log-arlpsu` delivers to `starlpsulogarchive` (verified 2026-12-04). (2) Build the alerts on role and policy assignment changes at `mg-arlpsu` using the fields above, then PIM activations, the workspace Resource Health alert, and the Entra tenant-setting alert. (3) Done: the Entra silent-source alert resolved by itself, about 2 hours late. Next: file the Microsoft case (text in the LOG-07 record) and wait for its answer before building the `mg-arlpsu` assignment alerts. (4) LOG-02: the immutability policy stays unlocked, John said do not lock (2026-12-04). (5) Follow-ups: a policy that creates the deleted-setting alert on each subscription, and a `denyAction` test. (6) KION-02: register `Microsoft.Insights` and `Microsoft.PolicyInsights`, then write the setting once and confirm rows.

**Assumptions as first built (resolved above except the categories).**
- The `diagnosticSettingsCategories` call does not work for a subscription in Gov, so the category list is copied from the built-in and untested.
- **No storage account role is granted.** The setting writes to storage, and Azure may require `listKeys` on the account. Shared key is off. If the deployment fails for storage, add a role on `starlpsulogarchive`, but the `CanNotDelete` lock then makes it hard to remove, so grant the narrowest role that works.
- The assignment also covers `arl-hub-sub` (`mg-decommissioned`), which has its own legacy `terraformDiagnostics` setting to another workspace. The two should coexist (different destinations). LEG-01 removes the subscription.
- A DINE policy only acts on new or changed subscriptions. Existing ones need a remediation task.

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
- **Sequencing:** the silent-source alerts were built 2026-12-04 after LOG-04 and LOG-05, one rule for the five subscriptions and one for `SigninLogs` and `AuditLogs` (see the LOG-07 build record). Add each new source to `alerts.monitored_subscriptions` in the logging config.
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
