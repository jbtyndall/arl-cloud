# Azure

Last updated: 2026-11-29

Not started. This folder is a placeholder so Azure docs have a home when the work begins.

## To document first

- Tenant and subscription inventory, and how subscriptions map to Kion.
- Sign-in from the command line (`az login`, `Connect-AzAccount`) and which tenant to use.
- Network design and the IP ranges Azure may use. Check `aws/govcloud/docs/networking/aws-ip-allocations.md` first so ranges do not overlap.
- Which compliance requirements apply (NIST 800-171, CMMC) and how they are enforced (Azure Policy is the SCP equivalent).

## Layout when populated

| Folder | What is in it |
|---|---|
| `docs/` | Design docs and findings |
| `policies/` | Azure Policy exports, if used |
| `monitoring/` | Monitoring code, if any is needed |
