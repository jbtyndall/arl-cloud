# Scripts

Last updated: 2026-12-07

PowerShell 7 scripts for operating the cloud environment. Lambda functions are Python and live with the platform they run on (for example `aws/govcloud/monitoring/`).

| Script | What it does |
|---|---|
| `aws/Add-SesSenderRole.ps1` | Creates an `ARL-SES-Sender-*` role in a member account for Shared Email Sending |
| `aws/Remove-SesSenderRole.ps1` | Deletes that role |
| `aws/Add-SesRecipient.ps1` | Creates a recipient email identity in a sending account's SES |
| `aws/Remove-SesRecipient.ps1` | Deletes a recipient email identity (email addresses only) |
| `aws/Undo-SesOnboarding.ps1` | Backs out roles, recipients, and optionally the SCP attachment for one account |
| `aws/Get-ProjectAwsInventory.ps1` | Read-only. Scans both GovCloud regions and sorts every resource as Project, Compliance, or Platform. Exits 1 if any list call failed. Takes about 2 minutes |
| `aws/Remove-ProjectAwsResources.ps1` | Account closure cleanup. Deletes only Project resources that no stack owns, after printing the plan and asking for the account ID. Supports `-WhatIf`. **Live deletes are untested.** The only live run was OEX (554608397257) with an empty plan. Test it on the next closure and update this note |
| `kion/Get-KionClosureState.ps1` | Read-only. For an AWS account number, shows the Kion project, OU, cloud access roles, and user groups by name. Marks each group Safe to remove or DO NOT TOUCH (central admin group, or used by another project), and lists the Entra group names to remove by hand. Exits 1 if any lookup failed |
| `kion/Close-KionProject.ps1` | Account closure in Kion. Deletes the project's cloud access roles and its own user groups, then moves the project to the Archive OU (cloud rules removed, financial history preserved, no spend plan). Never deletes the Kion account or project. Supports `-WhatIf`. Run live once on OEX (554608397257) on 2026-12-07. The move returns HTTP 201 and creates a new project |
| `azure/New-TerraformStateBackend.ps1` | One-time, idempotent. Creates the locked-down storage account for Azure Terraform state in `arlpsu-cloudops`. Supports `-WhatIf` |
| `azure/Get-AzureRbacState.ps1` | Read-only. Lists Azure role assignments, PIM eligibility, the default management group, and the `AZ-` groups, and flags dangling, standing-user, and expiring items. Exits 1 on any finding |

The `aws/` scripts support `-WhatIf` and `-Confirm`. They were run live in ARL-ITS-Sandbox on 2026-11-29. The four functions in `common/` (logging, CLI wrapper, member-account sign-in) are shared by all of them.

## Layout

| Folder | What is in it |
|---|---|
| `common/` | Shared module: logging, configuration, sign-in checks, and the Kion client |
| `aws/` | AWS-only scripts |
| `azure/` | Azure-only scripts |
| `kion/` | Kion-only scripts |
| `multicloud/` | Scripts that loop across clouds, such as inventory and audit reports |
| `tests/` | Pester tests, mainly for `common/` |

Create folders when the first script for them exists.

## Rules

- **Read-only by default.** A script that changes anything supports `-WhatIf` and `-Confirm`.
- **Log every write at INFO** with what changed, old -> new.
- **Comment-based help on every script and function**, with at least one copy-paste example.
- **One purpose per script, one function per file** in modules.
- **No secrets in the repo.** Kion API keys and Azure credentials come from SecretManagement, environment variables, or SSO sessions.
- **Always pass the AWS profile explicitly.** See `aws/README.md` for profile names.
- **Kion is the account list.** Multicloud scripts get accounts from Kion rather than a hand-maintained file. If Kion cannot supply something, keep a small inventory file next to the script and say why.
- **Fail with a clear message** that tells the operator what to do next, for example the exact `aws sso login` command when a token is expired.
