# Tagging and Naming Standards

Last updated: 2026-12-01

Applies to AWS and Azure. Azure resource naming details are in `../azure/docs/naming-and-tagging.md`.

Status: STANDARD, new as of 2026-12-01. Existing AWS resources were not audited against it. Items marked **Verify** were not tested.

## Rules

1. Lowercase for cloud resources and subscriptions or accounts. Uppercase for Entra groups.
2. Hyphens between words. No underscores, no spaces in names.
3. Mirror AWS in Azure unless there is a reason not to. Record the reason.
4. The last token of a group name is the role or access level, so names can be split from the right.
5. Names stay short. Purpose and owner go in the description or a tag.

## Accounts and subscriptions

| Rule | Detail |
|---|---|
| Platform | `arlpsu-<function>`: `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-shared` |
| ITS workloads | `arl-its` |
| Projects | `arl-<project>`, created by Kion. Kion's naming template must match this before the first project goes through it |
| Test project | `arl-its-testproject`. A fake research project that tests the Kion workflow. It is not a sandbox |

`arlpsu-shared` holds only services that many projects use and the platform team runs. It is deliberately empty until the first one exists.

## Entra group names

All uppercase, hyphen-separated, with the role or access level last.

| Prefix | Purpose | Examples |
|---|---|---|
| `LIC-` | License assignment | `LIC-M365-E5` |
| `APP-` | Access to an application or add-in, including deployment targeting | `APP-ARLEX-USER`, `APP-DCSONE-OFFICE-ADDIN` |
| `AZ-` | Azure RBAC at a scope | `AZ-MG-PLATFORM-OWNER`, `AZ-SUB-ARLPSU-SHARED-OWNER` |

- `DEP-` is retired. It had no meaning distinct from `APP-`. Rename `DEP-DCSONE-OFFICE-ADDIN` to `APP-DCSONE-OFFICE-ADDIN` and give the Outlook add-in group the same shape.
- `APP-ARLEX-Role-User` becomes `APP-ARLEX-USER`. Drop the `Role` token.
- Existing AWS groups (`AWS-Global-*`, `AWS-<Project>-Admins`, `APP-AWSCommercial-Role-<PermissionSetName>`) are left alone. Renaming them is a separate decision, not part of this standard.
- Display names in Entra are not unique. Search for a name before creating a group.
- Renaming a group does not change its object ID, so assignments by ID keep working. Check for scripts or dynamic rules that reference the old name. **Verify** per group.

### `AZ-` groups

Format: `AZ-<MG or SUB>-<scope name>-<role>`

- The scope name drops the `mg-` or `sub-` prefix. `MG` or `SUB` carries that.
- Name the scope where the role is assigned, not where a subscription currently sits. Subscriptions move between management groups.
- The role is the Azure built-in role name (`OWNER`, `CONTRIBUTOR`, `READER`). Use a custom role name only when a custom role exists.
- Cloud-only groups. Do not sync them from on-premises AD.
- Do not create per-project groups by hand. Kion probably manages them. **Verify** before creating any.
- Put the purpose and the owner in the group description.

## Tags

Same keys in AWS and Azure. Key names have spaces and capital letters exactly as shown, to match the existing AWS firewall tags and the arlex resource group.

| Key | Value | Required on |
|---|---|---|
| `Billing Code` | Penn State billing code, for example `01540.01` | Every resource group (Azure), every resource that costs money (AWS) |
| `Application` | What it is part of, for example `Firewall`, `arlex` | Same |
| `Environment` | `prod`, `test`, or `dev` | Same |
| `Owner` | A team name or group email, not a person | Subscriptions, accounts, and resource groups |
| `Name` | Short hostname or resource name | AWS resources that support it |

- Do not use tags to carry what the name already says. `Application` and `Environment` are the exceptions because Kion and cost reports filter on them.
- No tags that record who built it or with what (`CreatedBy`, `tf_module`). Planet's Terraform tags in `arl-hub-sub` are not carried forward.
- **Verify** what tags Kion applies to subscriptions and accounts it creates, and whether it enforces any. Reconcile with this table before the first Kion project.
- Azure tags do not inherit. A resource group tag is not on the resources inside it. Inheritance needs Azure Policy. See the Azure doc.
