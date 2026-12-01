# Azure Naming and Tagging

Last updated: 2026-12-01

Cloud-wide rules (subscription names, group names, tag keys) are in `../../docs/tagging-and-naming.md`. This doc covers Azure resources.

Status: STANDARD, new as of 2026-12-01. Nothing in `arl-hub-sub` follows it, and that subscription is being torn down, not renamed. Items marked **Verify** were not tested.

## Management groups

| Name | Holds |
|---|---|
| `mg-arlpsu` | Top level, directly under the Tenant Root Group. Policy and RBAC for the whole organization go here, not on the root |
| `mg-platform` | `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-shared` |
| `mg-projects` | `arl-its`, Kion-created project subscriptions, `arl-its-testproject` |
| `mg-decommissioned` | `arl-hub-sub` until it is cancelled |

There is no `mg-sandbox`. In Microsoft's landing zone pattern a sandbox is isolated, with loose policy and no network connectivity. Create one only when someone needs it. `arl-its-testproject` gets project policy and network access, so it belongs in `mg-projects`.

## Resource names

Format: `<type>-<area>-<workload>-<env>`

- `<type>` is the resource type abbreviation below.
- `<area>` is `its` for ITS-run resources or the project name.
- `<env>` is `prod`, `test`, or `dev`.
- No region token. ARL uses one region today (US Gov Virginia). Add one only when a second region exists, and then add it everywhere.

| Resource | Prefix | Example |
|---|---|---|
| Resource group | `rg-` | `rg-its-arlex-prod` |
| Virtual network | `vnet-` | `vnet-its-shared-prod` |
| Subnet | `snet-` | `snet-its-shared-prod-mgmt` |
| Network security group | `nsg-` | `nsg-its-shared-prod-mgmt` |
| Route table | `rt-` | `rt-its-shared-prod` |
| Virtual machine | `vm-` | `vm-its-rancher01` |
| Log Analytics workspace | `log-` | `log-arlpsu-prod` |
| Key vault | `kv-` | `kv-its-prod` |
| Storage account | `st` plus no hyphens | `stitsarlexprod` |

- Prefixes follow Microsoft's published abbreviations. **Verify** each against the current list before the first deployment.
- Storage account names allow only lowercase letters and numbers, 3 to 24 characters, and must be globally unique. **Verify** the limits.
- VNet names for the shared network keep the `its-*` area so they mirror the AWS VPC names, even though they live in `arlpsu-network`.
- Do not copy Planet's names (`rg-avd-prod-usgovvirginia-compute`). They carry a region token and an AVD workload that does not exist.

## Tags

Keys and meanings are in the cloud-wide doc. Azure specifics:

- Azure does not copy resource group tags onto resources. To inherit `Billing Code`, `Application`, and `Environment`, use the built-in Azure Policy "Inherit a tag from the resource group if missing". **Verify** the policy exists in Azure Government and test it before relying on it.
- Require `Billing Code` on resource groups with a deny policy at `mg-projects`, so every project resource group carries one. Assign it in audit mode first. **Verify** how Kion-created resource groups behave under it.
- Tag names are case-insensitive in Azure and tag values are case-sensitive. **Verify.**

## Subscription tags

Set on each subscription: `Owner`, `Billing Code`, and `Application` (for example `Network`, `Shared services`, `Logging`). `arlpsu-shared` also carries a purpose line in `tenant-and-subscriptions.md`. Only services consumed by many projects and run by the platform team go there.

## Groups

`AZ-` group names and the first groups to create are in the cloud-wide doc. Planned first groups, created after the management groups exist:

| Group | Role | Scope |
|---|---|---|
| `AZ-MG-ARLPSU-OWNER` | Owner | `mg-arlpsu` |
| `AZ-MG-ARLPSU-READER` | Reader | `mg-arlpsu` |

Owner is eligible through PIM, not standing, the same model as Global Administrator. **Verify** that the tenant license supports PIM for groups. If it does not, assign the roles to the group as eligible assignments on the management group.
