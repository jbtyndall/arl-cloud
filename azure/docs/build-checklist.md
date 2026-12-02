# Azure Build Checklist

Last updated: 2026-12-02

The one list of what is built, what is open, and what comes next for Azure. Detail lives in the linked docs. Update this file whenever Azure changes, and renumber nothing. A finished item keeps its ID.

Status values: Done, In progress, Blocked, Not started. Mark Done only after it was verified against the live tenant. "Verified" says how.

Run `scripts/azure/Get-AzureRbacState.ps1` to check the RBAC state (read-only).

## Current state (2026-12-02)

- Tenant, EA billing, five subscriptions, and the management group tree exist and are verified.
- Access runs through `AZ-ARLPSU-Owner` with PIM. Activation was used for real work and works. ss.jbt8's standing Owner assignments are removed.
- The default management group is `mg-projects`. Management group creation needs write permission.
- Terraform (`../terraform/`) now manages the foundation. It imported the existing management groups, subscriptions, placements, groups, PIM eligibility, and tenant settings, then built a new Kion app, service principal, secret, billing role, and Owner on `mg-projects`. The hand-built Kion app was deleted. `terraform plan` reports no changes.
- Kion has the billing role and Owner on `mg-projects`, both verified live. Kion itself is not connected to Azure yet. Read the new secret with `terraform output -raw kion_client_secret` in `azure/terraform`.
- Terraform state is remote (IAC-03), in `starlpsutfstateprod` in `arlpsu-shared`, with Entra-only access for `AZ-ARLPSU-Owner`. It holds the Kion secret. The local state files are deleted. The endpoint is public until IAC-06. New subscriptions need resource providers registered before first use, and the backend script registers `Microsoft.Storage`.
- Kion app client ID `932fa6ce-4e3e-45a1-8d73-fb4dc2e12da5`, service principal object ID `6e209841-91ba-49c1-a7eb-a89bd5550ac7`. The billing role is on enrollment account 414493.
- Run Terraform from `azure/terraform`: `terraform init "-backend-config=backend.hcl"`, then `terraform plan -var config_file=arlpsu.config.json -no-color`. It needs PIM Owner active. `plan` reports no changes as of 2026-12-02.
- The audit script reports 4 findings, all expected: two root User Access Administrator entries and two Owners on `arl-hub-sub`.
- Nothing is built for logging, networking, or policy. `arl-hub-sub` still holds the old experimental network.

## Next steps, in order

1. KION-01: Connect the Azure billing source in Kion with the new client ID and secret.
2. KION-02: Test with `arl-its-testproject`.
3. LEG-01: Tear down `arl-hub-sub`, one resource group at a time. Keep the arlex websites.
4. IAM-04: Test whether a Reader-only account can query Log Analytics, then assign the Reader group.
5. LOG-01: Build the log workspace and tamper protection in `arlpsu-logarchive`.

Also open, no order yet: IAC-04 (tag cleanup), IAC-05 (`end_date_relative` warning), IAC-06 (private endpoint for the state account, after the network build), KION-03 to KION-05.

KION-01 steps: John runs `terraform output -raw kion_client_secret` himself. Tenant ID is `a704ffbf-6752-4e15-9863-d25c5b90b2d1`, the client ID is above, and the EA is billing account 5373722. The field list and UI steps are in `../../kion/docs/azure-billing-source-setup.md`. Read that doc for what the Kion form asks for.

## IAM: Identity and access

Detail: `rbac-and-access.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| IAM-01 | `AZ-ARLPSU-Owner` group, role-assignable, with eligible Owner at `mg-arlpsu` | Done | Verified by the audit script and a PIM activation |
| IAM-02 | Remove ss.jbt8's standing Owner (7 assignments) | Done | Removed through the activation. Verified by the audit script |
| IAM-03 | Remove the dangling tenant-root Owner | Done | |
| IAM-04 | Assign Reader to `AZ-ARLPSU-Reader` at `mg-arlpsu` | Not started | First test that Reader can query Log Analytics. If not, add `Log Analytics Reader` |
| IAM-05 | Verify `AAD_PREMIUM_P2` for each person added to the Owner group | Not started | Only ss.jbt8 is confirmed |
| IAM-06 | Remove both root User Access Administrator entries | Blocked | After Kion is connected and tested (KION-02) |
| IAM-07 | Renew the Owner eligibility before 2027-12-01 23:27Z | Not started | Shared reminder not set. Outlook only, on John's calendar |
| IAM-08 | Splunk and Cortex role assignments | Not started | Direct assignments to service principals. Not designed |
| IAM-09 | Per-subscription groups | Not started | Only when someone needs different access on one subscription |

## TEN: Tenant, billing, and structure

Detail: `tenant-and-subscriptions.md`, `naming-and-tagging.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| TEN-01 | EA enrollment, enrollment accounts, Planet administrator removed | Done | |
| TEN-02 | Create `arl-its`, `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-shared` | Done | |
| TEN-03 | Management group tree and subscription placement | Done | Verified by the audit script |
| TEN-04 | Default management group `mg-projects` | Done | Verified by the audit script and the settings API |
| TEN-05 | Require write permission to create management groups | Done | Verified by the settings API |
| TEN-06 | Azure Policy guardrails (SCP equivalent) | Not started | Same as NET-08 |
| TEN-07 | Confirm whether the environment is CUI-bearing | Not started | Azure Government is assumed |
| TEN-08 | List the `ss.` accounts and who holds each | Not started | |
| TEN-09 | Map `7f35ef5c` to a person | Done | ss.mfw113, confirmed by the audit script |

## KION: Kion integration

Detail: `../../kion/docs/azure-billing-source-setup.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| KION-00 | Kion service principal: billing role and Owner on `mg-projects` | Done | Rebuilt by Terraform 2026-12-02. Owner verified by the audit script, billing role verified by listing the enrollment account assignments. Not tested with a real Kion subscription |
| KION-01 | Connect the Azure billing source in Kion | Not started | New client ID 932fa6ce. The secret expires 8760 hours after 2026-12-02. Put the date on a shared calendar |
| KION-02 | Test with `arl-its-testproject` | Not started | Finds out whether Kion makes Entra groups or assigns users. Also check whether the new subscription has resource providers registered. `arlpsu-shared` had `Microsoft.Storage` unregistered, which surfaced as `SubscriptionNotFound`. See the Terraform README troubleshooting |
| KION-03 | Second owner on the Kion app registration | Not started | Add the object ID to `kion.owners` in the config, then apply |
| KION-04 | Kion subscription naming template matches the standard | Not started | See `../../docs/tagging-and-naming.md` |
| KION-05 | Confirm what tags Kion applies to subscriptions | Not started | |

## LOG: Logging

| ID | Item | Status | Notes |
|---|---|---|---|
| LOG-01 | Log workspace in `arlpsu-logarchive` | Not started | |
| LOG-02 | Tamper protection: locked storage immutability, shared key access off, CanNotDelete lock | Not started | AWS uses Object Lock COMPLIANCE for 365 days |
| LOG-03 | Splunk and Cortex ingest design | Not started | Cortex is not mentioned elsewhere in this repo |

## LEG: Legacy `arl-hub-sub`

| ID | Item | Status | Notes |
|---|---|---|---|
| LEG-01 | Tear down `arl-hub-sub`, one resource group at a time | Not started | John approves each deletion. Keep the arlex websites |
| LEG-02 | Remove the leftover assignments on `arl-hub-sub` (two service principals, ss.jbt8 and ss.mfw113 Owner) | Not started | After LEG-01 |
| LEG-03 | Retire the Planet enrollment account (380748) | Not started | After LEG-01 |

## IAC: Infrastructure as code

Detail: `../terraform/README.md`.

| ID | Item | Status | Notes |
|---|---|---|---|
| IAC-01 | Terraform for the foundation (management groups, subscriptions, groups, PIM, tenant settings, Kion), driven by a JSON config | Done | Applied 2026-12-02. 17 resources imported, 6 created. Verified by a `plan` with no changes and the audit script |
| IAC-02 | Import the existing ARL resources and prove a clean plan | Done | `import {}` blocks in `imports.tf`, gated by `import_existing` (now false). The PIM assignment, settings, and subscriptions use `ignore_changes` to avoid replacement. See the Terraform README |
| IAC-03 | Remote state backend with restricted access | Done | Verified 2026-12-02. Script run and re-run, state migrated, `plan` against the remote state showed no changes, and the portal showed the blob, shared key access disabled, and the `CanNotDelete` lock. Local state files deleted. Versioning and soft delete were set by the script but not checked in the portal |
| IAC-04 | Tag cleanup: live tags `created-by` and `owner` on `arl-its` and `arlpsu-logarchive` do not match the naming standard (Owner, Billing Code, Application) | Not started | Change the config tags, then apply |
| IAC-05 | Replace deprecated `end_date_relative` on the Kion secret | Not started | Low priority. Warns on every plan. Use a `time_rotating` resource |
| IAC-06 | Make the state storage account private (private endpoint, public access off) | Not started | After the network build (NET-04 and later). Until then the account is public with Entra-only sign-in |

## NET: Network

Detail and steps: `admin-guide/azure-network-implementation.md`. Its NET IDs are used as is.

| ID | Item | Status |
|---|---|---|
| NET-00 | Gather tenant, subscription, and compliance facts | In progress |
| NET-01 | Decide hub topology, firewall, and region | Not started |
| NET-02 | Sign in from the command line | Done |
| NET-03 | Management group and subscription layout | Done |
| NET-04 to NET-10 | VNets, VPN, firewalls, DNS, policy, first spoke, Kion | Not started |

## Other

- The untracked AWS user guides (`aws/docs/getting-started.md`, `aws/docs/request-an-aws-account.md`) are separate work and are not part of this list.
- Commercial AWS inventory needs `! aws sso login --profile arlpsu-commercial`.
