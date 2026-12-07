# Kion

Last updated: 2026-12-07

Kion manages cloud accounts and cloud rules across clouds. Nothing beyond what is below has been documented yet.

## Known

- Kion manages AWS accounts and cloud rules, but not AWS Service Control Policies. Kion's AWS Service Control Policies page is empty. The SCPs live only in AWS Organizations. See `aws/README.md`.
- The Kion cloud access role `ProjectAdmin` creates the IAM role `CT-ProjectAdmin` in each project account: `AdministratorAccess` plus the customer managed policies `ARL-DenyVPCModifications` and `ARL-RestrictServices`. Checked 2026-12-02 in `gids-dcs` and `cino-de`. The IAM Identity Center permission set also named `ProjectAdmin` is a different thing and lacks both deny policies (see `aws/README.md` Open work).

## Docs

| Doc | Purpose |
|---|---|
| `docs/kion-api.md` | How to query and drive the Kion API: auth, the IDs that look alike, the read-only and write calls used so far, and what Kion needs in Azure |
| `docs/kion-azure-behavior.md` | What Kion does by itself when it creates and manages Azure subscriptions and roles, from the 2026-12-06 KION02 test. Includes the role definition write-scope problem |
| `azure-roles/arl-project-admin.json` | Reviewed source for the Kion Azure Role `ARL-ProjectAdmin` (KION07). Kion's copy must match this file. Paste the contents into the role's permissions field in Kion |
| `docs/kion-access-roles.md` | Plain-English walkthrough and diagram of how Kion user groups, cloud access roles, AWS IAM roles, and Azure roles fit together, and what to check when someone has no access |
| `docs/azure-billing-source-setup.md` | Plan for connecting Kion to the Azure Government EA and enabling subscription creation |
| `../azure/docs/guardrails-and-project-roles.md` | The Azure `ProjectAdmin` role and the Azure Policy baseline Kion projects get. Also records the AWS `CT-ProjectAdmin` role it mirrors |

## To document

- How Kion is connected to each AWS organization and, later, Azure.
- What a project, account, and funding source look like in Kion, and the account create/close workflow. The AWS closure side is in `aws/docs/admin-guide/account-closure/aws-account-closure.md`.
- Who owns the Kion API key and how it is rotated. The auth method and endpoints are in `docs/kion-api.md`.
