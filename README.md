# arl-cloud

Documentation, exports, scripts, and tools for ARL's cloud environments at Penn State. This repo exists because the original builder of the AWS environment left without documenting it. Anything learned about how the cloud environments work goes here.

Keep this repo private. Exports and docs contain account IDs.

## Layout

| Folder | What is in it |
|---|---|
| `docs/` | Cloud-wide docs that apply to every platform: standards, identity, compliance, decisions |
| `aws/` | AWS commercial and GovCloud. Start with `aws/README.md` for sign-in, environment facts, and open work |
| `azure/` | Azure. Stub for now. See `azure/README.md` |
| `kion/` | Kion, which manages accounts and cloud rules across clouds. Stub for now. See `kion/README.md` |
| `scripts/` | PowerShell operational scripts that run against one or more clouds. See `scripts/README.md` |
| `evidence/` | Dated compliance evidence, such as screenshots and exports captured for a specific request |
| `tools/` | Workstation fixes. `tools/aws-cli-tls-fix/` fixes AWS CLI `CERTIFICATE_VERIFY_FAILED` errors caused by ARL TLS inspection |

## Conventions

- Docs are `lowercase-with-hyphens.md`. `README.md` and `CLAUDE.md` are the only exceptions.
- Docs sit next to what they describe. A platform's docs, exports, and code live under that platform's folder. Only material that applies to every cloud goes in the top-level `docs/`.
- Operational scripts are PowerShell. Lambda functions are Python.
- Each doc has a "Last updated" date. Update it when the environment changes.
- Policy exports keep the name of the policy in the cloud (for example `ARL-Guardrails-Global.json`), so they are not renamed to match the doc convention.

## Open work

- GovCloud SES: `aws/govcloud/docs/centralized-ses-email-sending.md`, Section 9.
- Commercial CFO billing and Marketplace access: `aws/commercial/docs/commercial-payer-account-and-idc.md`, Section 4.4.
- Azure: not started. Needs a tenant and subscription inventory, sign-in instructions, and a decision on how it fits with Kion.
