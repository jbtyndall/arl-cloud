# Azure Tenant and Subscriptions

Last updated: 2026-12-01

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

Naming mirrors the AWS accounts: one subscription per AWS account, same name, lowercase. Platform subscriptions are created by hand. Project subscriptions are created by Kion (see `../../kion/docs/azure-billing-source-setup.md`).

| Subscription | ID | Billing (enrollment account) | Purpose | Kion project |
|---|---|---|---|---|
| arlpsu-logarchive | f0bd3630-f59b-4595-9886-75abdd8a7cd9 | ss.jbt8 (414493) | Central logs and billing exports. Mirrors AWS ARLPSU-LogArchive. Created 2026-12-01 | None |
| arlpsu-network | ddee1796-d605-49dc-bbcb-6dd5f3f492dc | ss.jbt8 (414493) | Hub VNets, firewalls, VPN, DNS. Platform. Has no AWS counterpart, because AWS keeps the network in ARL-ITS. Created 2026-12-01 | None |
| arlpsu-shared | d7727469-363b-47ba-9cca-f2618b95a18e | ss.jbt8 (414493) | Services many projects use and the platform team runs. Empty on purpose until the first one exists. Created 2026-12-01 | None |
| arl-its | e5ec96d6-6453-4562-b9ef-df33b3edcd1e | ss.jbt8 (414493) | ITS workloads only (Rancher, Splunk, the Exchange witness). Not platform. Mirrors the AWS ARL-ITS name. Created 2026-12-01 | Candidate |
| arl-hub-sub | aac7a51a-c879-4ea1-b186-ccf3f81cd4a1 | Rocco.Cuffari (380748) | Legacy. Built by Planet Technologies (tag `CreatedBy: Planet`). To be torn down and cancelled. Holds the arlex websites and the Entra audit log workspaces until they move | None |

`arl-its-testproject` is not in the table. Kion creates it as the first test, so it appears here after that.

### Why the platform is split from arl-its

In AWS, ARL-ITS holds the network, SES, and firewall monitoring next to ITS's own workloads, and it has become ITS's catch-all. Azure splits them. Platform subscriptions need rights that project policy would block, such as changing VNets and route tables. ITS workloads should get the same policy as any project. This departs from mirroring AWS on purpose. `arlpsu-shared` accepts only services that many projects use and the platform team runs.

There is no `arlpsu` subscription. The AWS ARLPSU account is the org management account, and its Azure equivalents are management groups, Azure Policy, and the EA enrollment, none of which are subscriptions.

## Management groups

Created 2026-12-01 by ss.jbt8. Creating them needed no tenant-root elevation. Moving subscriptions worked the same way. Layout and the reasons are in `naming-and-tagging.md`.

```
Tenant Root Group
└── mg-arlpsu
    ├── mg-platform         arlpsu-logarchive, arlpsu-network, arlpsu-shared
    ├── mg-projects         arl-its
    └── mg-decommissioned   arl-hub-sub
```

Writing the tenant-wide default management group setting returned AuthorizationFailed for ss.jbt8, who holds User Access Administrator at `/`. The cause is not confirmed. See `rbac-and-access.md` for the options to try.

Access to the management groups is in `rbac-and-access.md`. Two users hold User Access Administrator at `/` on purpose during the build-out, and that doc says when to remove it.

## Billing (Enterprise Agreement)

| Item | Value |
|---|---|
| Enrollment | Penn State University, billing account 5373722, EaIndirect, 2024-12-11 to 2027-12-31 |
| Payer | Azure has no master-payer subscription. The enrollment is the payer |
| Enrollment administrators | ss.jbt8, ss.mfw113 |
| Enrollment accounts (can create subscriptions) | ss.jbt8 (414493, added and activated 2026-12-01), ss.mfw113 (388908), Rocco.Cuffari (380748, Planet, to retire once arl-hub-sub is gone) |
| Removed 2026-12-01 | Enrollment administrator role for scarr@go-planet.com (Planet). He held no enrollment account, Azure RBAC, or Entra user in this tenant |
| Kion | Service principal 2d4d7561-0c4d-4d51-a1d0-1508141b92b4 holds Enrollment account subscription creator on 414493. See the Kion doc |

## Kion

Kion is not connected to Azure yet. Setup plan and IDs are in `../../kion/docs/azure-billing-source-setup.md`. Tracked as NET-10 in `admin-guide/azure-network-implementation.md`.

## Firewall management

Panorama (10.254.254.50) manages the AWS firewalls. The expectation is that NETM would manage Azure firewalls the same way. Azure firewalls would need a route to Panorama over the VPN before they can register, so the VPN comes first.

## Admin access

| Item | Detail |
|---|---|
| Break-glass account | admin@arlpsu.onmicrosoft.us (object ID 5491b90a-d7ea-468d-a83e-dd8d8fbe7bee). Standing Global Administrator. Protected by a YubiKey kept in the safe |
| Day-to-day admin accounts | `ss.<id>@arlpsu.onmicrosoft.us`. Eligible for Global Administrator through PIM, so activate the role before doing admin work |
| MFA for `ss.` accounts | Microsoft Authenticator |

## Open questions

- Is the environment CUI-bearing? Azure Government is assumed.
- Default management group. Not set yet. Until it is, a new subscription (including a Kion-created one) lands at the tenant root. Target is `mg-projects`.
- Management group policy. None assigned yet. RBAC status is in `rbac-and-access.md`.
- Should Splunk and Cortex read Azure logs? AWS has `ARL-Logging-SplunkAccess` and SQS keys for both in ARLPSU-LogArchive. Azure mirrors AWS, so plan for an equivalent. Cortex is not mentioned anywhere in this repo.
- Which `ss.` accounts exist, and who holds each one?
