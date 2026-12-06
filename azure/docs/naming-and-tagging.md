# Azure Naming and Tagging

Last updated: 2026-12-05

Cloud-wide rules (subscription names, group names, tag keys) are in `../../docs/tagging-and-naming.md`. This doc covers Azure resources.

Status: STANDARD, new as of 2026-12-01. Nothing in `arl-hub-sub` follows it, and that subscription is being torn down, not renamed. Items marked **Verify** were not tested.

## Management groups

| Name | Holds |
|---|---|
| `mg-arlpsu` | Top level, directly under the Tenant Root Group. Policy and RBAC for the whole organization go here, not on the root |
| `mg-platform` | `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops` |
| `mg-projects` | Kion-created project subscriptions, including `arl-its-infrastructure` and `arl-its-testproject`. `arl-its` until it is retired |
| `mg-decommissioned` | `arl-hub-sub` until it is cancelled |

There is no `mg-sandbox`. In Microsoft's landing zone pattern a sandbox is isolated, with loose policy and no network connectivity. Create one only when someone needs it. `arl-its-testproject` gets project policy and network access, so it belongs in `mg-projects`.

## Resource names

Format: `<type>-<area>-<workload>[-<env>]`

- `<type>` is the resource type abbreviation below.
- `<area>` is `arlpsu` for platform resources in the `mg-platform` subscriptions, `its` for ITS workloads in `arl-its-infrastructure`, or the project name for other projects. The project name is the subscription name without `arl-`, so `arl-div-project` becomes `div-project`.
- `<env>` is `test` or `dev`, and only when a prod twin of that resource exists. Prod carries no token. The `Environment` tag records it. Changed 2026-12-02: everything in the platform subscriptions is prod, so the token added nothing.
- No region token. ARL uses one region today (US Gov Virginia). Add one only when a second region exists, and then add it everywhere.

| Resource | Prefix | Example |
|---|---|---|
| Resource group | `rg-` | `rg-its-arlex` |
| Virtual network | `vnet-` | `vnet-arlpsu-security`, `vnet-its-infrastructure` |
| Subnet | `snet-` | `snet-its-infrastructure-workload` |
| Network security group | `nsg-` | `nsg-its-infrastructure-workload` |
| Route table | `rt-` | `rt-its-infrastructure` |
| Virtual machine | `vm-` | `vm-its-rancher01` |
| Log Analytics workspace | `log-` | `log-arlpsu` |
| Key vault | `kv-` | `kv-its` |
| Azure Monitor action group | `ag-` | `ag-arlpsu-logging` |
| Storage account | `st` plus no hyphens | `stitsarlex` |

- Prefixes are the abbreviations from Microsoft's Cloud Adoption Framework (CAF) list: [Abbreviation recommendations for Azure resources](https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/azure-best-practices/resource-abbreviations). Checked against the page on 2026-12-04: `rg`, `vnet`, `snet`, `nsg`, `rt`, `vm`, `log`, `kv`, `st`, `mg`, and `ag` all match. Look a new resource type up on that page before inventing a prefix.
- The CAF list has no entry for Azure Monitor alert rules, so ours use `alert-` (`alert-logging-diagnostic-setting-deleted`). It lists Azure Policy definitions as "descriptive", which is why ours read `dine-activity-log-central`.
- Storage account names allow only lowercase letters and numbers, 3 to 24 characters, and must be globally unique. **Verify** the limits.
- Platform network resources in `arlpsu-network` use `arlpsu`, not `its`. Changed 2026-12-05: `its` made the hub look like a place for ITS servers. The names no longer mirror the AWS VPC names.
- Do not copy Planet's names (`rg-avd-prod-usgovvirginia-compute`). They carry a region token and an AVD workload that does not exist.

## Tags

Keys and meanings are in the cloud-wide doc. Azure specifics:

- Azure does not copy resource group tags onto resources. To inherit `Billing Code`, `Application`, and `Environment`, use the built-in Azure Policy "Inherit a tag from the resource group if missing". **Verify** the policy exists in Azure Government and test it before relying on it.
- Require `Billing Code` on resource groups with a deny policy at `mg-projects`, so every project resource group carries one. Assign it in audit mode first. **Verify** how Kion-created resource groups behave under it.
- Tag names are case-insensitive in Azure and tag values are case-sensitive. **Verify.**

## Subscription tags

Set on each subscription: `Owner`, `Billing Code`, and `Application` (for example `Network`, `Cloud operations`, `Logging`). `arlpsu-cloudops` also carries a purpose line in `tenant-and-subscriptions.md`. Only the platform team's own operations go there (Terraform state, cost export, automation).

## Groups

`AZ-` name format is in the cloud-wide doc. The groups, roles, and assignments are in `rbac-and-access.md`. Created 2026-12-01:

| Group | Object ID | Role | Scope | Members |
|---|---|---|---|---|
| `AZ-ARLPSU-Owner` | 54514932-7a0c-4d37-9abc-57b7e40321ce | Owner | `mg-arlpsu` | ss.jbt8. Role-assignable, which can only be set at creation |
| `AZ-ARLPSU-Reader` | 1dd35686-ad5b-4929-9231-cf71e348e867 | Reader | `mg-arlpsu` | Empty. Not role-assignable. No role assigned yet |

- RBAC inherits down and only adds. Owner at `mg-arlpsu` is Owner on all three platform subscriptions, so there is no Owner group at `mg-platform` and no per-subscription Owner groups below `mg-arlpsu`.
- Tamper protection for the logs comes from locked storage immutability, not RBAC. Designed in `logging-design.md`, built under LOG-02.
- Owner is eligible through PIM for Azure resources. ss.jbt8 holds `AAD_PREMIUM_P2` (checked 2026-12-01). Every user who activates a role needs P2. **Verify** each person before adding them.
- Without P2, the fallback has no just-in-time access: a standing assignment on a small role-assignable group, Activity Log alerts on role and membership changes, and periodic manual review. Eligible assignments are PIM too, so they are not a fallback.
- Deferred until someone needs them: NETM (no Azure rights needed per John), log readers, Splunk and Cortex (direct assignments), `arlpsu-cloudops`.
