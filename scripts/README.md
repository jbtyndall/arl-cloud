# Scripts

Last updated: 2026-11-29

PowerShell 7 scripts for operating the cloud environment. Lambda functions are Python and live with the platform they run on (for example `aws/govcloud/monitoring/`).

No scripts exist yet. This file sets the rules for the first ones.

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
