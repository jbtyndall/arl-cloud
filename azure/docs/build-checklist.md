# Azure Build Checklist

Last updated: 2026-12-06

The one list of what is built, what is open, and what comes next for Azure. Detail lives in the linked docs. Update this file whenever Azure changes, and renumber nothing. A finished item keeps its ID.

Status values: Done, In progress, Blocked, Not started. Mark Done only after it was verified against the live tenant. "Verified" says how.

Run `scripts/azure/Get-AzureRbacState.ps1` to check the RBAC state (read-only).

## Current state (2026-12-02)

- Tenant, EA billing, five subscriptions, and the management group tree exist and are verified.
- Access runs through `AZ-ARLPSU-Owner` with PIM. Activation was used for real work and works. ss.jbt8's standing Owner assignments are removed.
- The default management group is `mg-projects`. Management group creation needs write permission.
- Terraform (`../terraform/`) now manages the foundation. It imported the existing management groups, subscriptions, placements, groups, PIM eligibility, and tenant settings, then built a new Kion app, service principal, secret, billing role, and Owner on `mg-projects`. The hand-built Kion app was deleted. `terraform plan` reports no changes.
- Kion has the billing role and Owner on `mg-projects`, both verified live. Kion's Test Tenant Connection passed on 2026-12-02. The cost export and its storage are built and a file has landed (KION06). Kion's Test Billing Connection passed on 2026-12-03 after NETM opened the egress rule (IT-232957, rule `EPNA03.01_AZURE_GOV_1`). Read the secret with `terraform output -raw kion_client_secret` in `azure/terraform`.
- Terraform state is remote (IAC03), in `starlpsutfstateprod` in `arlpsu-cloudops`, with Entra-only access for `AZ-ARLPSU-Owner`. It holds the Kion secret. The local state files are deleted. The endpoint is public until IAC06. New subscriptions need resource providers registered before first use, and the backend script registers `Microsoft.Storage`.
- Kion app client ID `932fa6ce-4e3e-45a1-8d73-fb4dc2e12da5`, service principal object ID `6e209841-91ba-49c1-a7eb-a89bd5550ac7`. The billing role is on enrollment account 414493.
- Run Terraform from `azure/terraform`: `terraform init "-backend-config=backend.hcl"`, then `terraform plan -var config_file=arlpsu.config.json -no-color`. It needs PIM Owner active. `plan` reports no changes as of 2026-12-02.
- The audit script reports 4 findings, all expected: two root User Access Administrator entries and two Owners on `arl-hub-sub`.
- Logging: the central workspace `log-arlpsu` and its resource group lock are built (LOG01, 2026-12-02), in a separate Terraform root `../terraform/logging`. Entra sign-in, audit, non-interactive, service principal, managed identity, and provisioning logs send to it since 2026-12-03 (LOG04, done 2026-12-04, setting `diag-entra-log-arlpsu`; the two legacy settings in `arl-hub-sub` are deleted). Activity Log from all five subscriptions sends to it and to the archive (LOG05 and POL10, done 2026-12-04, after a write to each setting started workspace delivery). The evidence storage account `starlpsulogarchive` is built unlocked (LOG02, 2026-12-03), and the Entra setting writes hourly blobs to it (verified 2026-12-04). The four resource providers (OperationalInsights, Insights, Storage, Security) are registered on `arlpsu-logarchive`. The shared mailbox `azure@arl.psu.edu` (IT-232993) exists as a cloud-only mailbox, and John confirmed its settings. An action group to it and a diagnostic-setting-deleted alert are built in `../terraform/logging/alerts.tf`, applied and verified live 2026-12-02 (both enabled, receiver `azure@arl.psu.edu`). Email delivery confirmed by John 2026-12-02 (action group test and an outside message both arrived at `azure@`). The silent-source alerts (`alert-logging-silent-activity-log`, `alert-logging-silent-entra`) are built and verified under LOG07 (2026-12-04), and so is a diagnostic setting on `mg-arlpsu` that delivers only some management group events (see LOG07).
- NET01 proposal written 2026-12-05 (`networking/azure-networking-design.md`, with diagram), awaiting approval. Nothing is built for networking, policy, or Defender. `arl-hub-sub` still holds the old experimental network, the Entra audit log workspaces, and the only policy assignment (NIST 800-171, subscription scope).
- `arl-its` is empty and will be replaced by a Kion-created `arl-its-infrastructure` (TEN10). The Terraform provider now points at `arlpsu-cloudops` (IAC07, done 2026-12-05, `plan` reported no changes).

## Next steps, in order

Reordered 2026-12-02 after an architecture review. Guardrails, logging, and Defender come before Kion creates any subscription, because Kion's Owner on `mg-projects` would otherwise vend subscriptions with no policy and no audit trail. `arl-hub-sub` teardown is last because it holds the Entra audit log workspaces and the only compliance policy in the tenant. Detail for the new items is in `guardrails-and-project-roles.md`.

NETM ticket IT-232957 is closed. Kion hosts reach the three Azure Government endpoints and Test Billing Connection passed (2026-12-03).

1. Quick access fixes, no dependencies: IAM06 (remove both root User Access Administrator entries, on hold until the Global Administrator elevation path is verified), IAC07 (done 2026-12-05, Terraform provider moved off `arl-its`), IAM10 (record and tighten the Owner PIM settings, notification done 2026-12-05, the rest waits on IAM12), IAM11 (break-glass sign-in alert), and IAM11b (second break-glass account, waits for safe access).
2. NET01: Network design decisions. In progress: proposal and diagram written 2026-12-05 (`networking/azure-networking-design.md`), awaiting John's approval. Firewall (VM-Series, NETM through Panorama) and connectivity between all three datacenters are decided. NETM acceptance of VM-Series is assumed, not yet confirmed. The ARL network is 10.0.0.0/8, so the 10.10.0.0/16 question is closed. Routes to ARL keep all five AWS prefixes, and the VPN ticket asks NETM why the non-10 ones exist. Cloud-team checks done 2026-12-05 (VPN Gateway SKUs, DNS Private Resolver, GatewaySubnet rules, Allowed locations, VM-Series in the Gov marketplace). Left: firewall interface layout and NAT with NETM, VM-Series licensing, and John's approval. On 2026-12-05 John chose one platform VNet (`vnet-arlpsu-security`, DNS resolver in the hub, no Management VNet) and the `arlpsu` area for platform resources. Example projects: `arl-its-infrastructure` (10.252.192.0/22) and `arl-div-project` (10.252.64.0/24). Also settles the POL04 to POL07 inputs, Private DNS, and who vends project VNets.
3. DEF01 and DEF02: Defender for Cloud. Conversation after the network.
4. LOG02, LOG04, LOG05, LOG06 (LOG01 is done): Tamper protection in `arlpsu-logarchive`, Entra sign-in and audit logs moved off `arl-hub-sub`, the Activity Log policy, and retention.
5. POL01 to POL11: Policy baseline at `mg-arlpsu`, including the NIST 800-171 initiative moved off `arl-hub-sub`.
6. KION07: Built, not applied (option a decided 2026-12-06). Apply the Kion writer role, create the `ARL-ProjectAdmin` Kion Azure Role, and wire it to the `ProjectAdmin` cloud access role.
7. KION02: Discovery test done 2026-12-06 and cleaned up. Run a second test with a new subscription after the policy baseline and `ARL-ProjectAdmin` exist, to confirm they apply.
8. TEN10: Kion creates `arl-its-infrastructure`, then retire `arl-its`.
9. IAM04 and IAM12: Reader group for the SysAdmins, and a second Owner.
10. NET04 onward: Build the network.
11. LEG01 to LEG03: Tear down `arl-hub-sub`, last. Keep the arlex websites.

Also open, no order yet: LOG08, LOG09, LOG10, IAC04 (tag cleanup), IAC05 (`end_date_relative` warning), IAC06 (private endpoint for the state account, after the network build), IAC08 (split state per area), KION03 to KION05, KION08, LOG07, TEN07, TEN11, TEN12, IAM13, BUD01.

KION01 status: Test Tenant Connection passed. The Azure Billing Export screen asks for a storage primary endpoint, container, and prefix, and has no credential fields. Those come from KION06. Test Billing Connection passed 2026-12-03 with prefix `kion/billing`. Field values and UI steps are in `../../kion/docs/azure-billing-source-setup.md`.

## IAM: Identity and access

Detail: `rbac-and-access.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| IAM01 | `AZ-ARLPSU-Owner` group, role-assignable, with eligible Owner at `mg-arlpsu` | Done | Verified by the audit script and a PIM activation |
| IAM02 | Remove ss.jbt8's standing Owner (7 assignments) | Done | Removed through the activation. Verified by the audit script |
| IAM03 | Remove the dangling tenant-root Owner | Done | |
| IAM04 | Assign Reader to `AZ-ARLPSU-Reader` at `mg-arlpsu` | Not started | First test that Reader can query Log Analytics. If not, add `Log Analytics Reader` |
| IAM05 | Verify `AAD_PREMIUM_P2` for each person added to the Owner group | Not started | Only ss.jbt8 is confirmed |
| IAM06 | Remove both root User Access Administrator entries | Not started | **On hold (John, 2026-12-05).** Unblocked 2026-12-02: no longer waits on KION02. Global Administrator elevation covers the rare need, but that path is not verified: confirm John or another admin holds Global Administrator eligibility in PIM and that the "Access management for Azure resources" toggle works before removing the last standing path. Steps in `rbac-and-access.md` |
| IAM07 | Renew the Owner eligibility before 2027-12-01 23:27Z | Not started | Shared reminder not set. Outlook only, on John's calendar |
| IAM08 | Splunk and Cortex role assignments | Not started | Direct assignments to service principals. Not designed |
| IAM09 | Per-subscription groups | Not started | Only when someone needs different access on one subscription |
| IAM10 | Record and tighten the PIM settings for Owner at `mg-arlpsu`: 4-hour max, MFA, justification, approval, notification to a team mailbox, and a condition that blocks granting Owner, User Access Administrator, and Role Based Access Control Administrator | In progress | Targets in `rbac-and-access.md`. Approval needs IAM12 first. **Notification done 2026-12-05:** the Owner policy at `mg-arlpsu` emails `azure@arl.psu.edu` (plus the default admin recipients) on activation, set in `../terraform/pim-owner-notification.tf`. Verified live: read-back shows the recipient, `terraform plan` clean, and a real activation sent an email to `azure@`. `azapi_update_resource` fails (the API rejects PUT, 400 "Not implemented exception"), so the file uses `azapi_resource_action` with PATCH, which does not detect portal drift. The apply finished cleanly, but the live value already matched, so it is not known whether it sent the PATCH. **Not done:** 4-hour maximum, MFA, justification, approval (needs IAM12), and the assignment condition. Record the current values in `rbac-and-access.md` first |
| IAM11 | Break-glass sign-in alert on `SigninLogs` (alert `alert-logging-breakglass-signin`, existing action group) | Done | **Done and verified 2026-12-05.** `alert-logging-breakglass-signin` read back live: severity 0, enabled, every 5 minutes over 30 minutes, mute 30 minutes, `UserPrincipalName` dimension, query on `5491b90a-…` only, `terraform plan` clean. A test sign-in by `ss.jbt8` produced an email at `azure@` that names the account. Not tested: a real `admin@` sign-in (the YubiKey is in the safe), and the Sev0 label in the email was not seen. Account list is `alerts.breakglass_account_object_ids` in the logging config. Record: `logging-design.md`, IAM11 record |
| IAM11b | Second break-glass account, excluded from Conditional Access, added to the alert list | Not started | **Revisit week of 2026-12-07, when John has safe access** (second YubiKey). Add its object ID to `breakglass_account_object_ids` and to the CA exclusions (currently by user object ID in five policies) |
| IAM12 | Second member of `AZ-ARLPSU-Owner` (ss.mfw113) | Not started | After IAM05 confirms P2 |
| IAM13 | Quarterly Entra access review on `AZ-ARLPSU-Owner` | Not started | Terraform ignores membership, so nothing else reviews it. **Verify** licensing |

## TEN: Tenant, billing, and structure

Detail: `tenant-and-subscriptions.md`, `naming-and-tagging.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| TEN01 | EA enrollment, enrollment accounts, Planet administrator removed | Done | |
| TEN02 | Create `arl-its`, `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops` | Done | |
| TEN03 | Management group tree and subscription placement | Done | Verified by the audit script |
| TEN04 | Default management group `mg-projects` | Done | Verified by the audit script and the settings API |
| TEN05 | Require write permission to create management groups | Done | Verified by the settings API |
| TEN06 | Azure Policy guardrails (SCP equivalent) | Not started | Split into POL01 to POL11. Same as NET08 |
| TEN07 | Confirm whether the environment is CUI-bearing | Not started | Azure Government is assumed. Decides whether POL02 moves from audit to enforcement |
| TEN08 | List the `ss.` accounts and who holds each | Not started | |
| TEN09 | Map `7f35ef5c` to a person | Done | ss.mfw113, confirmed by the audit script |
| TEN10 | Replace `arl-its` with Kion-created `arl-its-infrastructure` | Not started | Decided 2026-12-02. `arl-its` is empty (checked 2026-12-02). After IAC07 and KION02. Steps in `tenant-and-subscriptions.md` |
| TEN11 | Ask Penn State procurement whether the EA (ends 2027-12-31) renews as an EA or moves to a Microsoft Customer Agreement | Not started | MCA changes the billing scopes Kion, Terraform, and the cost export use |
| TEN12 | Confirm enrollment 5373722 holds only ARL subscriptions | Not started | Kion ingests the whole billing account |
| TEN13 | Rename `arlpsu-shared` to `arlpsu-cloudops` | Done | Decided and applied 2026-12-03 (John). "Shared" described who uses it and would become a junk drawer. Verified live: ARM returns display name `arlpsu-cloudops`, state Enabled (`az account list` still showed the old name from its local cache), `plan` clean after removing the one-time `moved.tf` and import block. Terraform alias stays `arlpsu-shared` (config `alias`), because changing an alias replaces the subscription |

## KION: Kion integration

Detail: `../../kion/docs/azure-billing-source-setup.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| KION00 | Kion service principal: billing role and Owner on `mg-projects` | Done | Rebuilt by Terraform 2026-12-02. Owner verified by the audit script, billing role verified by listing the enrollment account assignments. Not tested with a real Kion subscription |
| KION01 | Connect the Azure billing source in Kion | In progress | Test Tenant Connection passed 2026-12-02. Test Billing Connection passed 2026-12-03 (endpoint `starlpsucostexports`, container `costexports`, prefix `kion/billing`). Allow Subscription Creation is on (John, 2026-12-03). Invoices show in Kion (December 2026, $32.76 total, all under "Subscriptions not in Kion"). The second app owner was dropped (not needed). Still open: confirm the billing start date (`2026-12`) against the first CSV. The secret expires 8760 hours after 2026-12-02. Outlook reminder set on John's calendar for 2027-11-02. A shared calendar item is still needed |
| KION02 | Test with `arl-its-testproject` | In progress | Finds out whether Kion makes Entra groups or assigns users. Also check whether the new subscription has resource providers registered. `arlpsu-cloudops` had `Microsoft.Storage` unregistered, which surfaced as `SubscriptionNotFound`. See the Terraform README troubleshooting. Also record what Kion does for Defender: is `Microsoft.Security` registered, is a security contact set, are any Defender plans on, and which management group it lands in. This decides how DEF01 is enforced. Delete the test subscription afterward. **2026-12-06 discovery test done and cleaned up** (findings in `../../kion/docs/kion-azure-behavior.md`): Kion puts the subscription in `mg-projects`, applies no tags, registers no providers, sets no Defender contact, and gives `ss.jbt8` standing Owner. Kion assigns its per-CAR custom role to the user, with no Entra group. Cleanup verified: Kion objects and the temporary Azure role and assignments are removed, and the test subscription reads `Warned` (cancel requested). **Still open:** re-check the subscription reads `Disabled`, and run a second test after POL01 to POL11 and KION07 are built to confirm the policies and project role apply |
| KION03 | Second owner on the Kion app registration | Not started | Add the object ID to `kion.owners` in the config, then apply |
| KION04 | Kion subscription naming template matches the standard | Not started | See `../../docs/tagging-and-naming.md`. 2026-12-06 test: Kion's account name matched the subscription name, but the naming template was not exercised. Look at the template setting in Kion before the second KION02 test |
| KION05 | Confirm what tags Kion applies to subscriptions | Done | Verified in the 2026-12-06 KION02 test: Kion applied no tags to the new subscription. Tags must come from policy (POL) or Kion cloud rules |
| KION06 | Azure Billing Export for Kion: storage account, daily AmortizedCost export, Kion read role | Done | Applied 2026-12-02 from `../terraform/cost-export.tf`. Verified live: export `billing` is Active, daily, AmortizedCost. Storage `starlpsucostexports` in `arlpsu-cloudops` has Kion's Storage Blob Data Reader on the container. Blobs are at `kion/billing/20261201-20261231/<run>/` (listed 2026-12-03). Kion's Test Billing Connection passed 2026-12-03 with endpoint `https://starlpsucostexports.blob.core.usgovcloudapi.net`, container `costexports`, prefix `kion/billing`. It first failed 2026-12-02 because the Kion VPC egress firewall blocked the Azure Government hostnames. NETM ticket IT-232957 opened rule `EPNA03.01_AZURE_GOV_1` on 2026-12-03, and `curl` from both Kion hosts (10.251.255.40 and 10.251.255.16) returned HTTP responses for Resource Manager, Graph, storage, and login. The docs briefly carried the wrong account name `starlpsucostexportprod`, now corrected. Shared key access is on, a documented exception (Terraform README Risks) |
| KION07 | Give Kion a permanent role definition writer role on the platform subscriptions, and define `ARL-ProjectAdmin` as a Kion Azure Role used by the Kion `ProjectAdmin` cloud access role | In progress | Mirrors AWS `CT-ProjectAdmin`. Design in `guardrails-and-project-roles.md`. **Decided 2026-12-06: option (a).** Built, not yet applied or verified: `Kion-RoleDefinition-Writer` and its assignment to Kion's service principal at `mg-platform` (`azure/terraform/kion.tf`, `terraform validate` passes), and the permissions in `kion/azure-roles/arl-project-admin.json` (operation names checked with `az provider operation show`). The Kion Azure Role cannot carry the assignment condition (Kion's schema has no condition field), so `roleAssignments/write` and `delete` are blocked for project admins. Remaining: John runs `terraform apply`, a read confirms the assignment, John creates the Kion Azure Role `ARL-ProjectAdmin` in Kion and attaches it to `ProjectAdmin`, and the second KION02 run confirms it works |
| KION08 | Harden the Kion service principal: workload identity Conditional Access to Kion's egress addresses, a certificate instead of a secret if Kion supports it, and a sign-in alert | Not started | **Verify** licensing and Kion support |
| KION09 | Attach the platform subscriptions to Kion project 5, "ITS Organization Management" (the project that holds the AWS payer, management, and log archive accounts) | In progress | Decided 2026-12-03 to mirror AWS. Kion service principal has Reader (not Owner) on `mg-platform`: created by hand 2026-12-03, adopted into `../terraform/kion.tf` as `kion_platform_reader` (`platform_management_group` in the config, applied 2026-12-03). `arlpsu-network` linked to the cache with `POST /v3/payer/3/link-account` (Azure EA is billing source 3, payer 2) and attached with `POST /v3/account-cache/55/convert/5?start_datecode=202612` (Kion account 76). Verified live: Kion access check true, and no role, policy, resource group, or tag change on the subscription. Project 5 has no cloud rules and only the AWS `BillingAdmin` access role, so nothing applies to Azure. `arlpsu-cloudops` (renamed from `arlpsu-shared`, TEN13) was linked and attached the same way 2026-12-03 (Kion account 77, access check true, same before and after result: no role, policy, or tag change; its resource groups are `rg-arlpsu-costexports` and `rg-arlpsu-tfstate-prod`). Reader grant is now in Terraform and applied (imported, `plan` clean). Open: `arlpsu-logarchive` after LOG02. `arl-hub-sub` is not in Kion's unlinked list and stays out. Watch project 5's overburn notification once real spend arrives |

## LOG: Logging

| ID | Item | Status | Notes |
|---|---|---|---|
| LOG01 | Log workspace in `arlpsu-logarchive` | Done | Applied 2026-12-02 from `../terraform/logging`. Verified live with `az`: `log-arlpsu` in `rg-arlpsu-logarchive`, usgovvirginia, PerGB2018, 90 days interactive, no daily cap, state Succeeded, and the CanNotDelete lock on the resource group. Renamed 2026-12-02 to drop `-prod` (recreated, verified live, plan clean). No `Billing Code` tag yet (code not supplied). Total retention (archive tier) is not set, see LOG06. Design: `logging-design.md` |
| LOG02 | Tamper protection: locked storage immutability, shared key access off, CanNotDelete lock | In progress | Account `starlpsulogarchive` built and verified live 2026-12-03 (`terraform apply` in `../terraform/logging`, plan clean): GRS, TLS 1.2, shared key off, no anonymous access, versioning, 7-day soft delete, account-level version WORM policy 365 days with protected appends, state **Unlocked**, lifecycle delete at 548 days, covered by the resource group `CanNotDelete` lock. Design changed from one container to an account-level policy after Gov tests (diagnostic settings create their own containers), see `logging-design.md` decision 2. No cool tier: append blobs cannot be tiered (tested). **Not done:** (1) lock the policy, permanent. **John said do not lock (2026-12-04).** LOG04 and LOG05 data now lands, so revisit after enforcement is tested (overwrite and delete attempts) and Microsoft answers item 2; (2) Microsoft answer on whether subscription cancellation destroys locked data, John asks; (3) delete throwaway `rg-arlpsu-logarchive-test` (two locked 1-day accounts) on or after 2026-12-06, Outlook reminder set. No readers or role assignments yet (LOG03) |
| LOG03 | Splunk and Cortex ingest design | Not started | Cortex is not mentioned elsewhere in this repo. On AWS, Cortex appears to share `Splunk-SQS-CloudTrailLogs` with Splunk, so the two may compete for messages (unverified). Both need `sqs:DeleteMessage`, so neither is read-only |
| LOG04 | Entra diagnostic settings (sign-in, audit, service principal sign-in, and risk logs if licensed) to the new workspace and archive storage | Done | **Done and verified live 2026-12-04.** The two legacy settings in `arl-hub-sub` are deleted (John ran each); `az rest` shows only `diag-entra-log-arlpsu` and `terraform plan` is clean. Blobs verified: 21 to 24 hourly append blobs in each of the six containers, with an unlocked immutability policy until 2027-12-04 on the blob (raw HEAD headers; `az storage blob show` wrongly shows null), and version-level WORM enabled on all six containers. Enforcement was not tested by an overwrite or delete attempt. Interactive `SigninLogs` matches the legacy workspace exactly from 01:01 UTC 2026-12-04 (57 rows each); 6 legacy rows from 23:42 to 01:00 UTC are missing from the new workspace, from the unstable first delivery. Risk and agent categories have no events, so they are unproven. Applied 2026-12-03 from `../terraform/logging/entra-diagnostics.tf`: one setting `diag-entra-log-arlpsu`, 12 categories, workspace and `starlpsulogarchive`, `plan` clean. Needs Global Administrator and `AZ-ARLPSU-Owner` active, **and a fresh token**: the first apply failed 403 until `az logout && az login`, because the token from before the PIM activation lacked the Global Administrator claim. No root elevation was needed. **First delivery stalled:** the setting delivered nothing for over an hour (workspace-only too), then data started within minutes of a portal edit and save (about 23:21 UTC). The cause is unproven (portal save or a late first delivery). A Terraform in-place update did not remove a category the live setting kept, so check live state with `az rest` after any Terraform change to it. Workspace delivery verified 2026-12-03 (sign-in, non-interactive, service principal, managed identity, audit). Storage: six `insights-logs-*` containers appeared (audit, sign-in, non-interactive, service principal, managed identity, provisioning; none yet for the risk categories, which have no events), seen 2026-12-04 11:48 UTC. A temporary `Storage Blob Data Reader` assignment for John on `starlpsulogarchive` was used for the blob check (see `logging-design.md`). It cannot be deleted while the `CanNotDelete` lock is on `rg-arlpsu-logarchive`, so it stays until LOG03. The tenant setting is not covered by the deleted-setting alert, see LOG07 |
| LOG05 | Activity Log diagnostic setting on every subscription by policy (DeployIfNotExists), plus a diagnostic setting on `mg-arlpsu` | Done | The org trail equivalent. Same as POL10. Before KION02. Applied 2026-12-04 from `../terraform/activity-log-policy.tf` (custom DINE definition, assignment at `mg-arlpsu`, and for its identity: `Monitoring Contributor` at the management group, `Log Analytics Contributor` on the workspace, and the custom role `ARL-LogArchive-DiagnosticWriter` on `starlpsulogarchive`). Remediation `rem-activity-log-3` succeeded on all five subscriptions and `diag-activity-log-arlpsu` exists on each (8 categories, workspace and storage), read back live. Verified 2026-12-04: `terraform plan` clean, and `insights-activity-logs` holds blobs for all five subscriptions (they arrived about 50 to 55 minutes after creation, unaided). **Verified 2026-12-04:** `AzureActivity` rows exist for all five subscriptions. The workspace side stayed silent until each setting was written to (portal save or an identical `az rest` PUT), the same as the Entra stall, so a new subscription may need that write. The `mg-arlpsu` gap was confirmed and closed under LOG07 (2026-12-04): setting `diag-mg-activity-log-arlpsu`, see LOG07. Needed `Microsoft.Insights` and `Microsoft.PolicyInsights` registered on `arl-its`, `arlpsu-network`, and `arlpsu-cloudops` (done by John), which KION02 must cover for new subscriptions. Details in `logging-design.md` (LOG05 build record) |
| LOG06 | Decide log retention | Not started | AWS keeps 365 days in Object Lock. 800-171 3.3.1 needs a defined, defensible period. Set total retention per table to 365 days (a table setting, not on the workspace). The DFARS 7012 90-day preservation figure is from memory, so verify it |
| LOG07 | Alerts on role assignment changes at `mg-arlpsu`, policy assignment and exemption changes, PIM activations, and break-glass sign-ins | In progress | Started 2026-12-04 on branch `feat/log-07-logging-alerts`. **Built and verified live 2026-12-04:** (1) silent-source scheduled query alerts `alert-logging-silent-activity-log` (2 days, the five subscriptions) and `alert-logging-silent-entra` (1 day, `SigninLogs` and `AuditLogs`), applied from `../terraform/logging/silent-source-alert.tf`, read back with `az rest`, and a fake source fired and the email reached `azure@`; (2) the `mg-arlpsu` gap was real: a policy assignment written at `mg-arlpsu` never reached `AzureActivity` through the subscription settings, so setting `diag-mg-activity-log-arlpsu` (Administrative and Policy, workspace and `starlpsulogarchive`) was built in `../terraform/activity-log-mg-setting.tf` and applied. It delivered to the workspace only after an identical `az rest` PUT, the same stall as LOG04 and LOG05. Management group rows arrive with empty `SubscriptionId` and `ResourceId`, so alerts match on `Hierarchy`, `Authorization_d.scope`, or `Properties_d.entity`. Storage delivery verified (blobs under `MANAGEMENTGROUPS/MG-ARLPSU` appeared unaided 4 to 6 minutes after creation, and they also hold some subscription events, so duplicates are possible). **Break-glass sign-in alert: built and verified 2026-12-05 under IAM11.** **Not done:** alerts on role and policy assignment changes at `mg-arlpsu` (**blocked**: the management group export delivered only 2 of 7 test events to the workspace and archive, so an alert could miss a real change; Microsoft case to file, see the build record), workspace Resource Health, and the Entra tenant setting; the Entra silent-source alert took about 2 hours to resolve after its test source was removed, which is slow resolution, not a fault. **Covered another way:** PIM activation alerting is the PIM notification under IAM10, not a log alert. The management group export is unreliable for it, and PIM sends the email itself. **Dropped:** per-subscription deleted-setting alerts (Azure rejects a multi-subscription scope, `ScopeIsInvalid`). Follow-ups: a policy that creates that alert on each subscription, and a test of Azure Policy `denyAction` on diagnostic setting deletes. Record: `logging-design.md`, LOG07 build record. After LOG04 and LOG05. Also holds the silent-source query alert, one source at a time, and an alert per diagnostic setting scope (see `logging-design.md`, decision 7). Also add a Resource Health alert on the workspace, and verify scheduled query alerts v2 work in Azure Government before relying on them |
| LOG08 | Log cost: Government pricing and measured ingestion volume | Not started | Read the US Gov Virginia rates in the Azure pricing calculator (ingestion, retention past 90 days, archive, cool and GRS blob) and query `Usage` on the legacy workspaces in `arl-hub-sub`. Decide on a commitment tier (starts at 100 GB/day) only after that. Fill the numbers into `logging-design.md` decision 6 |
| LOG09 | `Billing Code` tag on the logging resource group and workspace | Not started | Value not supplied. Add it to `terraform/logging/arlpsu.config.json` and `config.example.json`. Same gap as IAC04 and POL09 |
| LOG10 | `azure@arl.psu.edu` follow-ups | Not started | FullAccess is jbt8 and mfw113 (IT-232993). Move to a group. Defender security contact and billing contacts could point at `azure@`, and where each is set today was not checked. Separate ticket: `aws@arl.psu.edu` has four stale FullAccess grants (crk5070, nag3, ath10, baj10) to confirm and remove |

## LEG: Legacy `arl-hub-sub`

| ID | Item | Status | Notes |
|---|---|---|---|
| LEG01 | Tear down `arl-hub-sub`, one resource group at a time | Not started | Last. John approves each deletion. Keep the arlex websites. Not before LOG04 (Entra log workspaces) and POL02 (the NIST 800-171 assignment lives here) |
| LEG02 | Remove the leftover assignments on `arl-hub-sub` (two service principals, ss.jbt8 and ss.mfw113 Owner) | Not started | After LEG01 |
| LEG03 | Retire the Planet enrollment account (380748) | Not started | After LEG01 |

## IAC: Infrastructure as code

Detail: `../terraform/README.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| IAC01 | Terraform for the foundation (management groups, subscriptions, groups, PIM, tenant settings, Kion), driven by a JSON config | Done | Applied 2026-12-02. 17 resources imported, 6 created. Verified by a `plan` with no changes and the audit script |
| IAC02 | Import the existing ARL resources and prove a clean plan | Done | `import {}` blocks in `imports.tf`, gated by `import_existing` (now false). The PIM assignment, settings, and subscriptions use `ignore_changes` to avoid replacement. See the Terraform README |
| IAC03 | Remote state backend with restricted access | Done | Verified 2026-12-02. Script run and re-run, state migrated, `plan` against the remote state showed no changes, and the portal showed the blob, shared key access disabled, and the `CanNotDelete` lock. Local state files deleted. Versioning and soft delete were set by the script but not checked in the portal |
| IAC04 | Tag cleanup: live tags `created-by` and `owner` on `arl-its` and `arlpsu-logarchive` do not match the naming standard (Owner, Billing Code, Application) | Not started | Change the config tags, then apply |
| IAC05 | Replace deprecated `end_date_relative` on the Kion secret | Not started | Low priority. Warns on every plan. Use a `time_rotating` resource |
| IAC06 | Make the state storage account private (private endpoint, public access off) | Not started | After the network build (NET04 and later). Until then the account is public with Entra-only sign-in |
| IAC07 | Point `provider_subscription_id` at `arlpsu-cloudops` instead of `arl-its` | Done | Done 2026-12-05. `plan` reported no changes against the live tenant after the switch. `arl-its` is under Kion's Owner and is being retired (TEN10). |
| IAC08 | Separate root modules and state for policy, logging, and network | In progress | Decided 2026-12-02: separate root per area. Logging is built (`../terraform/logging`, state key `azure-logging.tfstate`). Policy and network are not split yet |

## POL: Azure Policy baseline

Detail: `guardrails-and-project-roles.md`. Each POL ID there is one policy or initiative assignment.

| ID | Item | Status | Notes |
|---|---|---|---|
| POL01 | Allowed locations | Not started | Region pair from NET01 |
| POL02 | NIST SP 800-171 Rev. 2 initiative, audit, at `mg-arlpsu` | Not started | Replaces the `arl-hub-sub` assignment. Before LEG01 |
| POL03 | Deny public IPs outside `mg-platform` | Not started | |
| POL04 | Deny peering except to the hub | Not started | Needs the hub VNet ID from NET01 |
| POL05 | Deny gateways, NAT, Virtual WAN, Azure Firewall, and Bastion outside `mg-platform` | Not started | |
| POL06 | Every project subnet routes `0.0.0.0/0` to the firewall | Not started | Needs the firewall address from NET01 |
| POL07 | Central `privatelink` zones only, with Private Endpoint DNS registration | Not started | Needs the zone list from NET01 |
| POL08 | Deny new resources in `mg-decommissioned` | Not started | Test against the `arl-hub-sub` teardown first: deletes must still work |
| POL09 | Require the `Billing Code` tag | Not started | Audit first |
| POL10 | Activity Log to the workspace on every subscription | Done | Same as LOG05 |
| POL11 | Storage and database security defaults | Not started | |

## DEF: Defender for Cloud

| ID | Item | Status | Notes |
|---|---|---|---|
| DEF01 | Foundational CSPM (free) and the regulatory compliance dashboard on every subscription, with the security contact set to a team mailbox | In progress | GuardDuty and Security Hub equivalent. Before KION02. **Verify** plan availability in Azure Government. 2026-12-06: registered `Microsoft.Security` on `arlpsu-network` and `arlpsu-cloudops` (`arlpsu-logarchive` already had it). Set a placeholder security contact (`azure@arl.psu.edu`, 814-865-2886, alerts On at High, Owner role notifications On) on `arlpsu-logarchive`, `arlpsu-network`, and `arlpsu-cloudops`. **Switch to ARL CND (`unclass.CND@arl.psu.edu`, 814-865-3227, the AWS SECURITY alternate contact) after build and test, before DEF02**, to avoid false positives while testing. `arl-hub-sub` and `arl-its` left alone (teardown). Still open: switch the contact to ARL CND after build and test (before DEF02), CSPM and compliance dashboard, Azure Government plan availability, and how Kion-created subscriptions get the contact (built-in policies are audit-only; ALZ `Deploy-ASC-SecurityContacts` is the DeployIfNotExists candidate. Read 2026-12-06: needs the `[[` escapes removed and the `northeurope` deployment location changed for Azure Government, untested). **KION02 (2026-12-06) answered it:** Kion registers no `Microsoft.Security` and sets no security contact on a new subscription, so the contact and providers must be enforced by policy on `mg-projects`. Still open: which policy, and the Azure Government fixes above |
| DEF02 | Decide the paid Defender plans (Servers, Storage, Key Vault, Resource Manager, and so on) and enable them by policy at `mg-arlpsu` | Not started | Discussion after the network design |

## BUD: Budgets

| ID | Item | Status | Notes |
|---|---|---|---|
| BUD01 | Budgets and cost alerts per subscription, or confirm Kion funding sources cover it | Not started | Write down which one owns it |

## NET: Network

Detail and steps: `admin-guide/azure-network-implementation.md`. Its NET IDs are used as is.

| ID | Item | Status |
|---|---|---|
| NET00 | Gather tenant, subscription, and compliance facts | In progress |
| NET01 | Decide hub topology, firewall, region, zones, Private DNS, and who vends project VNets | In progress |
| NET02 | Sign in from the command line | Done |
| NET03 | Management group and subscription layout | Done |
| NET04 to NET10 | VNets, VPN, firewalls, DNS, policy, first spoke, Kion | Not started |

## Other

- The untracked AWS user guides (`aws/docs/getting-started.md`, `aws/docs/request-an-aws-account.md`) are separate work and are not part of this list.
- Commercial AWS inventory needs `! aws sso login --profile arlpsu-commercial`.
