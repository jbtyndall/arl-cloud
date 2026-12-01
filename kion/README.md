# Kion

Last updated: 2026-11-29

Kion manages cloud accounts and cloud rules across clouds. Nothing beyond what is below has been documented yet.

## Known

- Kion manages AWS accounts and cloud rules, but not AWS Service Control Policies. Kion's AWS Service Control Policies page is empty. The SCPs live only in AWS Organizations. See `aws/README.md`.

## Docs

| Doc | Purpose |
|---|---|
| `docs/azure-billing-source-setup.md` | Plan for connecting Kion to the Azure Government EA and enabling subscription creation |

## To document

- How Kion is connected to each AWS organization and, later, Azure.
- What a project, account, and funding source look like in Kion, and the account create/close workflow. The AWS closure side is in `aws/docs/admin-guide/account-closure/aws-account-closure.md`.
- Kion API access for scripts (see `scripts/README.md`): auth method, who owns the API key, and which endpoints the scripts need.
