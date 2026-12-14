# Azure Tenant and Subscriptions

Last updated: 2026-12-14

## Tenant

| Item | Value |
|---|---|
| Cloud | Azure Government (the `.onmicrosoft.us` domain confirms this) |
| Tenant ID | a704ffbf-6752-4e15-9863-d25c5b90b2d1 |
| Primary domain | arl.psu.edu |
| Initial domain | arlpsu.onmicrosoft.us |
| Identity source | Entra ID synced from ARL on-premises identity |
| Primary region | US Gov Virginia (usgovvirginia). US-only. Not yet confirmed against service availability |

## Subscriptions

Naming mirrors the AWS accounts: one subscription per AWS account, same name, lowercase. Platform subscriptions are created by hand and attached to the Kion project "ITS Organization Management" (as the AWS organization accounts are), for spend reporting only. Kion has Reader on `mg-platform`, no Owner. Project subscriptions are created by Kion (see `../../kion/docs/azure-billing-source-setup.md`).

| Subscription | ID | Billing (enrollment account) | Purpose | Kion project |
|---|---|---|---|---|
| arlpsu-logarchive | f0bd3630-f59b-4595-9886-75abdd8a7cd9 | ss.jbt8 (414493) | Central logs and billing exports. Mirrors AWS ARLPSU-LogArchive. Created 2026-12-01 | None |
| arlpsu-network | ddee1796-d605-49dc-bbcb-6dd5f3f492dc | ss.jbt8 (414493) | Hub VNets, firewalls, VPN, DNS. Platform. Has no AWS counterpart, because AWS keeps the network in ARL-ITS. Created 2026-12-01 | Kion project 5 "ITS Organization Management" (Kion account 76, attached 2026-12-03) |
| arlpsu-cloudops | d7727469-363b-47ba-9cca-f2618b95a18e | ss.jbt8 (414493) | Platform team operations: Terraform state, cost export, and later automation. Named `arlpsu-shared` until 2026-12-03. Holds the Terraform state (`starlpsutfstateprod`) and the Kion cost export (`starlpsucostexports`). Created 2026-12-01 | Kion project 5 "ITS Organization Management" (Kion account 77, attached 2026-12-03) |
| arl-its | e5ec96d6-6453-4562-b9ef-df33b3edcd1e | ss.jbt8 (414493) | To be replaced by `arl-its-infrastructure`, created by Kion (TEN-10). Empty: no resource groups, no resources, and no direct role or policy assignments (checked 2026-12-02). Created by hand 2026-12-01 | None. Retire after the replacement exists |
| arl-hub-sub | aac7a51a-c879-4ea1-b186-ccf3f81cd4a1 | Rocco.Cuffari (380748) | Legacy. Built by Planet Technologies (tag `CreatedBy: Planet`). To be torn down and cancelled. Holds the arlex websites and the Entra audit log workspaces until they move | None |

`arl-its-testproject` and `arl-its-infrastructure` are not in the table. Kion creates them, so they appear here after that.

### Why the platform is split from ITS workloads

In AWS, ARL-ITS holds the network, SES, and firewall monitoring next to ITS's own workloads, and it has become ITS's catch-all. Azure splits them. Platform subscriptions need rights that project policy would block, such as changing VNets and route tables. ITS workloads get the same policy as any project. This departs from mirroring AWS on purpose.

### ITS workloads are a Kion project: `arl-its-infrastructure`

Decided 2026-12-02 (John). ITS workloads (Rancher, Splunk, the Exchange witness) go in `arl-its-infrastructure`, owned by the Infrastructure group, and it is treated as just another project:

- Kion creates it, so it gets the same policy, project role, budget, and funding source as any project.
- The name says who owns it. A subscription with one owning team is harder to turn into a junk drawer. Another ITS team that needs Azure gets its own project (`arl-its-<team>`), not a resource group in this one.
- It replaces `arl-its`, which was created by hand and is empty.

Renaming `arl-its` in place would work (the display name changes in seconds with `az account subscription rename`), but the alias, Terraform key, and creation path would still say hand-built, and Kion would have to adopt it. Kion creating a new one is cleaner because nothing is in the old one. Steps, tracked as TEN-10:

1. Point `provider_subscription_id` in `arlpsu.config.json` at `arlpsu-cloudops` (IAC-07), so Terraform no longer depends on `arl-its`. `plan` should show no changes.
2. After KION-02, create `arl-its-infrastructure` in Kion.
3. Remove `arl-its` from Terraform with a `removed {}` block (`lifecycle { destroy = false }`) so the `prevent_destroy` subscription leaves the state without being cancelled by Terraform. `plan` should show one resource and one placement removed from state, nothing destroyed.
4. Cancel `arl-its` by hand. John approves. Azure keeps a cancelled subscription for 90 days before deleting it.

### `arlpsu-cloudops` holds platform tooling

Redefined 2026-12-02. It was "empty until a multi-project service exists", but the Terraform state and the Kion cost export went there because both are platform tooling with no better home. Renamed from `arlpsu-shared` to `arlpsu-cloudops` on 2026-12-03, because "shared" described who uses it and would have become a junk drawer. The Azure alias is still `arlpsu-shared`, because changing an alias replaces the subscription. Rule: it holds only the platform team's own operations. Project workloads never go here. Logs go in `arlpsu-logarchive`, not here.

## Management groups

Created 2026-12-01 by ss.jbt8. Creating them needed no tenant-root elevation. Moving subscriptions worked the same way. Layout and the reasons are in `naming-and-tagging.md`.

```
Tenant Root Group
└── mg-arlpsu
    ├── mg-platform         arlpsu-logarchive, arlpsu-network, arlpsu-cloudops
    ├── mg-projects         arl-its (to be replaced by arl-its-infrastructure), Kion projects
    └── mg-decommissioned   arl-hub-sub
```

### Tenant settings

Set 2026-12-01 in the portal (Management groups, Settings). Read back through the API the same day.

| Setting | Value | Why |
|---|---|---|
| Default management group for new subscriptions | `mg-projects` | A new subscription, including one Kion creates, lands under `mg-arlpsu` and not at the tenant root |
| Require write permissions for creating new management groups | On | By default any user in the tenant can create management groups. With it on, creating one needs write access on the parent |

Changing either one needs the `Microsoft.Management/managementGroups/settings/write` action. User Access Administrator at `/` does not include it. The error was AuthorizationFailed in both the CLI and the portal until ss.jbt8 was granted Hierarchy Settings Administrator (`350f8d15-c687-4448-8ae1-157740a3936d`) at `/` for the change. That grant was temporary (assignment `023c2854-7ee4-43b8-80c7-bd037764e3cf`) and was removed the same day. The audit script confirmed it was gone. Not tested: Kion creating management groups with the second setting on. Its planned Owner on `mg-projects` should cover that.

Access to the management groups is in `rbac-and-access.md`. Two users hold User Access Administrator at `/` on purpose during the build-out, and that doc says when to remove it.

## Billing (Enterprise Agreement)

| Item | Value |
|---|---|
| Enrollment | Penn State University, billing account 5373722, EaIndirect, 2024-12-11 to 2027-12-31. Ask Penn State procurement what the renewal will be (TEN-11). If it moves to a Microsoft Customer Agreement, the enrollment account scope, Kion's billing role, the cost export scope, and the Kion billing source all change. Also confirm the enrollment holds only ARL subscriptions (TEN-12), because Kion ingests the whole billing account |
| Payer | Azure has no master-payer subscription. The enrollment is the payer |
| Enrollment administrators | ss.jbt8, ss.mfw113 |
| Enrollment accounts (can create subscriptions) | ss.jbt8 (414493, added and activated 2026-12-01), ss.mfw113 (388908), Rocco.Cuffari (380748, Planet, to retire once arl-hub-sub is gone) |
| Removed 2026-12-01 | Enrollment administrator role for scarr@go-planet.com (Planet). He held no enrollment account, Azure RBAC, or Entra user in this tenant |
| Kion | Service principal 6e209841-91ba-49c1-a7eb-a89bd5550ac7 holds Enrollment account subscription creator on 414493. See the Kion doc |

## Kion

Kion's tenant connection works. The billing source waits on a firewall change. Setup and IDs are in `../../kion/docs/azure-billing-source-setup.md`, and the project role and guardrails are in `guardrails-and-project-roles.md`.

## Firewall management

Panorama (10.254.254.50) manages the AWS firewalls. The expectation is that NETM would manage Azure firewalls the same way. Azure firewalls would need a route to Panorama over the VPN before they can register, so the VPN comes first.

## Admin access

| Item | Detail |
|---|---|
| Break-glass account | admin@arlpsu.onmicrosoft.us (object ID 5491b90a-d7ea-468d-a83e-dd8d8fbe7bee). Standing Global Administrator. Protected by a YubiKey kept in the safe. Microsoft recommends two, excluded from Conditional Access, with an alert on any sign-in. A sign-in alert is built (IAM-11, `alert-logging-breakglass-signin`). Add a second account (IAM-11b, waits for safe access) |
| Day-to-day admin accounts | `ss.<id>@arlpsu.onmicrosoft.us`. Eligible for Global Administrator through PIM, so activate the role before doing admin work |
| MFA for `ss.` accounts | Microsoft Authenticator |

## Conditional Access: SIL REN

Conditional Access is managed in the portal, not in Terraform. `ARLPSU-Internal-Block External Access` blocks all apps from every location that is not excluded. Entra sees the public address after NAT, so private ranges never match.

| Item | Detail |
|---|---|
| Named location `SIL REN NAT` | ID `0d857819-6ffb-42ce-ae40-5431956efd38`. `146.186.7.66/32`, trusted. The external address of the SIL Cisco Firepower 2110 (IT-221751). If NETM changes it, update the location or SIL sign-ins fail with error 53003 |
| Exclusion | Excluded on `ARLPSU-Internal-Block External Access`, alongside AWS GovCloud, CallTower, DC NAT, Host NAT, NetSkope, and VPN NAT |
| Policy `ARLPSU-SIL-Block All Apps Except Chat` | ID `af25db02-49c5-4c5e-b782-4318998403e8`. Enabled 2026-12-14. Blocks every app except Chat (`80e447b3-b469-4c3a-b3e7-0daa5dbe2cf1`) for sign-ins from `SIL REN NAT`. Break-glass and `f30b9908-ce6c-4fc1-bb05-68fa50e97b92` are excluded |

- The two policies work together. The exclusion lets the SIL past the first block, and the SIL policy limits it to Chat. Disabling or deleting the SIL policy gives the SIL full access.
- Microsoft Graph cannot be targeted or excluded in Conditional Access. If Chat sign-in fails from the SIL because of this policy, set the policy back to report-only.
- Status: enabled without a report-only result. No SIL sign-in had been checked as of 2026-12-14.

## Open questions

- Is the environment CUI-bearing? Azure Government is assumed.
- Management group policy. None assigned yet. The baseline is designed in `guardrails-and-project-roles.md`. RBAC status is in `rbac-and-access.md`.
- Should Splunk and Cortex read Azure logs? Yes, plan for an equivalent. In ARLPSU-LogArchive, Splunk uses `ARL-Splunk-LogRetrievalRole` and `ARL-Splunk-CrossAccountRole`, and Cortex uses `ARL-CortexRols`. Both read through SQS queues. Checked 2026-12-02. Details in `logging-design.md`.
- Which `ss.` accounts exist, and who holds each one?
