# Kion: Azure Billing Source Setup

Last updated: 2026-12-03

Status: The Azure side is built (app, service principal, secret, billing role, Owner on `mg-projects`), by Terraform on 2026-12-02. The Kion billing source exists and Test Tenant Connection passed. NETM opened the egress rule on 2026-12-03 (IT-232957) and both Kion hosts now reach the Azure Government endpoints (see Network access). Test Billing Connection passed on 2026-12-03 with prefix `kion/billing`. Next: turn on Allow Subscription Creation (KION-02). Items marked **Verify** were not confirmed against Kion or Azure Government documentation.

Source: Kion support article "Enabling Azure account creation" (https://support.kion.io/articles/7842640412-enabling-azure-account-creation). It covers EA only partly and says nothing about Azure Government, app registration API permissions, or client secret guidance.

## Goal

Kion creates and manages Azure subscriptions for projects, the way it manages AWS accounts. Platform subscriptions (`arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops`) are created by hand and are not part of this setup. ITS workloads are a Kion project (`arl-its-infrastructure`), created by Kion after `arl-its-testproject` works. The project role and the guardrails that must exist first are in `../../azure/docs/guardrails-and-project-roles.md`.

## What exists today

| Item | Detail |
|---|---|
| Kion billing sources | One: "ARL Master Payer" (AWS, 193147501194) |
| Kion version needed | 3.8.0 or later for EA subscription creation. **Verify** the ARL version |
| Azure EA | Penn State University, billing account 5373722, EaIndirect, ends 2027-12-31 |
| Enrollment accounts | Rocco.Cuffari (380748, Planet, to be retired), ss.mfw113 (388908), ss.jbt8 (414493) |
| Existing Kion apps in Entra | "Kion" and "Kion SCIM" (SSO and provisioning, no secrets). Neither is for billing. Do not reuse them |
| Removed | "Kion App Registration" (app ID 2df8d27e-4cb2-43ed-9a1e-39e90d5ab4e1, created 2025-01-09). Likely an earlier failed attempt at this setup. When deleted it had no service principal in the directory and a secret that expired 2025-07-08. Deleted 2026-12-01. Entra keeps it restorable for 30 days |
| Removed | Owner at the Tenant Root Group for service principal e2c51ca6-8efe-46e2-82e8-897e05746e45, created 2025-01-09. The principal no longer existed. Probably left by the app above, not confirmed. Deleted 2026-12-01. An earlier version of this doc said that app had no role assignments, which was wrong. The check used the app ID, and the assignment was keyed by the service principal ID |

## Recommended billing source values

| Field | Value | Reason |
|---|---|---|
| Account type | Azure EA Government | Matches the tenant |
| Billing source name | ARL Azure EA | Parallels "ARL Master Payer". Name by the billing relationship, not the cloud product |
| Domain | arlpsu.onmicrosoft.us | Already prefilled and correct |
| Billing start date | December 1, 2026 | Current month. The first export CSV (2026-12-02) already has rows, so check its contents before settling on this date |
| App ID and client secret | From the new app registration below | |
| Allow Resource Group Creation | Off | ARL uses one subscription per project, so Kion has no need to create resource groups |
| Allow Subscription Creation | Turn on after the billing source tests clean | The article places it on the Edit page, not the Add page |

## App registration (Entra)

| Setting | Value |
|---|---|
| Name | Kion Azure Billing Source. Rename if the naming convention changes it |
| Supported account types | Single tenant (this directory only) |
| Redirect URI | None |
| Client secret | Kion's form accepts only a secret, not a certificate. Entra caps secrets at 24 months. Use 12 months, put the expiry on a shared calendar, and record it below. The 2025-01-09 app is a reminder of what happens when the secret expires unnoticed |
| Owners | Two people, not only John |
| API permissions | Not stated in the article. **Verify** with Kion before adding any |

Record after creation (never the secret itself):

| Item | Value |
|---|---|
| App registration | Kion Azure Billing Source, created 2026-12-02 by Terraform (`azure/terraform/kion.tf`). Single tenant, no redirect URI. It replaced the hand-built app from 2026-12-01 (client ID 37be0e26), which was deleted |
| Application (client) ID | 932fa6ce-4e3e-45a1-8d73-fb4dc2e12da5 |
| App registration object ID | 6e88d234-f51c-4fff-ae2f-5214194ce525 |
| Service principal object ID (Enterprise application, "Managed application in local directory") | 6e209841-91ba-49c1-a7eb-a89bd5550ac7 |
| Owners | ss.jbt8. A second owner is still needed |
| Secret created / expires | Created 2026-12-02 by Terraform, valid 8760 hours (12 months). Read it with `terraform output -raw kion_client_secret` from `azure/terraform`. It is also in the Terraform state file. Rotate before it expires |
| Billing role assigned | 2026-12-02 by Terraform. Assignment ID b527b79d-b0ed-5e4f-98ee-a26e90aae22b, Enrollment account subscription creator on enrollment account 414493. Verified 2026-12-02 by listing the assignments. Not yet tested by creating a subscription |

## Billing role for subscription creation

Assign the app's service principal the **Enrollment account subscription creator** role on an enrollment account. Role definition ID `a0bcee42-bf30-4d1b-926a-48d21664ef71`. Checked against this EA on 2026-12-01. It reads: "gives the user permissions to create a subscription under the enrollment account."

The article does this with a PUT to the `billingRoleAssignments` endpoint under the enrollment account, `api-version=2019-10-01-preview`, with `principalId`, `principalTenantId`, and `roleDefinitionId`. The caller must be able to make role assignments. Use the Azure Government endpoint (`management.usgovcloudapi.net`) instead of the public one. **Verify.**

Open decision: which enrollment account. Subscriptions Kion creates are billed under it.
- `ss.jbt8` (414493) is the working choice. It is the account John owns.
- An enrollment account owner is a person. If that person leaves, the account needs a new owner. Revisit once the team settles on a shared owner.
- Do not use Rocco's account. It is being retired.

## Cost file types (FOCUS and Azure Billing Export)

The Add Billing Source form asks for a file type, FOCUS, Azure Billing Export, or both. Kion reads cost data from files that Azure Cost Management exports on a schedule. When both are selected, Kion prefers FOCUS each month and falls back to the Azure export. This needs a storage account that holds the exports and that Kion can read.

- The exports API on the enrollment (5373722) answered on 2026-12-01 and returned no exports. That confirms nothing exists yet. It does not show whether FOCUS is supported in Azure Government.
- The storage account is in `arlpsu-cloudops` (`starlpsucostexports`), as platform tooling. Billing data is not a log, so it does not go in `arlpsu-logarchive`.
- Plan: start with Azure Billing Export. Add FOCUS only if Azure Government supports it.
- **Verify** what Kion asks for on the next screen (storage account, container, credentials) and the required Azure permissions. The Kion support site search was not reachable, so this has not been read from Kion's docs.

### Billing export form (seen 2026-12-02)

After Test Tenant Connection passed, the Azure Billing Export form asks for: Storage Primary Endpoint, Storage Container, Storage Prefix, Allow Subscription Creation (so it is on the Add page, not only Edit), and Skip Billing Source Validation (leave off). There are no credential fields, so Kion reads the storage through the app's service principal. The form wants an AmortizedCost export for amortized costs.

Built by `azure/terraform/cost-export.tf` (KION-06). Values to enter once it is applied:

| Field | Value |
|---|---|
| Storage Primary Endpoint | `https://starlpsucostexports.blob.core.usgovcloudapi.net` |
| Storage Container | `costexports` |
| Storage Prefix | `kion/billing` |

Applied and verified live 2026-12-02: the export `billing` is Active and daily (next run 22:00Z), and Kion's service principal has `Storage Blob Data Reader` on the container. A manual run wrote a manifest and a CSV to the container the same day, so the container is not empty. Whether that role is enough is unverified until Test Billing Connection can reach the storage. Shared key access is on for this account because the export service requires it (see the Terraform README, Risks).

### Network access (found 2026-12-02)

Test Billing Connection failed with "Something was wrong with the http request or response." From the Kion host (10.251.255.40, account 301228987260, ARL-ITS-KION), `curl` results:

| Endpoint | Result |
|---|---|
| `login.microsoftonline.us` | Works (HTTP 302), most likely through the existing M365 Government firewall rule |
| `management.usgovcloudapi.net` | Blocked |
| `graph.microsoft.us` | Blocked |
| `starlpsucostexports.blob.core.usgovcloudapi.net` | Blocked |

Blocked means the TCP connect succeeds, the TLS Client Hello goes out, and the session is reset before any ServerHello (`SSL_ERROR_SYSCALL`). The same endpoints work from a workstation and the storage account has no network rules, so the cause is almost certainly a hostname-based deny on the AWS egress firewall. NETM has not confirmed that.

Requested in NETM ticket IT-232957 (submitted 2026-12-02): outbound TCP 443 from the Kion VPC CIDR (10.251.255.0/24, because instance IPs change) to the three blocked FQDNs, named exactly. No `*.usgovcloudapi.net` wildcard, because it would let the whole VPC reach any Azure Government service. The Resource Manager and Graph entries are needed for subscription creation and role assignment (KION-02), not only billing.

Test Tenant Connection passed anyway. It probably needs only the token endpoint, or Kion's own traffic takes a different path than the shell. Not verified.

Resolved 2026-12-03: Tyler Rhoads (NETM) created rule `EPNA03.01_AZURE_GOV_1`. Rechecked from both Kion hosts (ip-10-251-255-40 and ip-10-251-255-16, us-gov-west-1) with `curl`:

| Endpoint | HTTP code |
|---|---|
| `management.usgovcloudapi.net` | 400 |
| `graph.microsoft.us` | 301 |
| `starlpsucostexports.blob.core.usgovcloudapi.net` | 400 |
| `login.microsoftonline.us` | 302 |

Every code is a real HTTP response, so TLS completes. The first recheck used the wrong storage hostname (`starlpsucostexportprod`, which does not exist and fails DNS from the VPC and from a workstation). The correct account is `starlpsucostexports`, per `arlpsu.config.json`, and the docs now say so. The 2026-12-02 "blocked" result for the blob host used the wrong name, so it is not evidence about that endpoint. Management and Graph were reset before the rule, which is the firewall's doing.

Result: Test Billing Connection passed on 2026-12-03 with the endpoint, container, and prefix `kion/billing` from the table above. The live blob path is `kion/billing/20261201-20261231/<run>/manifest.json`.

## Azure RBAC for Kion

Kion also needs Azure RBAC to manage subscriptions it creates. Kion's documentation says its service needs the Owner role on the management group it manages. For ARL that is `mg-projects`, not `mg-arlpsu`, so Kion has no rights on the platform subscriptions.

- Assign the Kion service principal (6e209841-91ba-49c1-a7eb-a89bd5550ac7) Owner on `mg-projects`, directly and not through a group. Done 2026-12-02 by Terraform (assignment d82fa40f-594f-49aa-66bb-0bc16033f385). Verified by `Get-AzureRbacState.ps1`. Not tested with a real Kion subscription.
- Whether Kion creates Entra groups or assigns roles to users is not documented. Test it with a cloud access role on `arl-its-testproject`. Group naming is in `../../docs/tagging-and-naming.md`.
- Other RBAC is in `../../azure/docs/rbac-and-access.md`.

## Order of operations

1. Confirm the Kion version supports EA subscription creation.
2. Create the app registration and secret. Record the IDs and expiry above.
3. Assign the Enrollment account subscription creator role to the service principal.
4. Create the billing source in Kion and run Test Tenant Connection.
5. Edit the billing source and turn on Allow Subscription Creation.
6. Management groups exist (created 2026-12-01). Set the default management group to `mg-projects` so Kion-created subscriptions do not land at the tenant root. Done (checklist TEN-04). Whether Kion honors it is unverified.
7. Set the subscription naming template in Kion before the first project goes through it.
8. First test: let Kion create `arl-its-testproject`, a fake research project owned by ITS. It is not a sandbox.

## Open items

- Kion version.
- Kion's required Graph and Azure RBAC permissions for Azure Government.
- Second owner on the new app registration. Only ss.jbt8 owns it today.
- Whether Kion places new subscriptions in a management group by itself or leaves them at the tenant root.
