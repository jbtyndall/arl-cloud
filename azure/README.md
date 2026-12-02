# Azure

Last updated: 2026-12-02

Planning. arl-hub-sub already holds experimental networking (VNets, a VPN gateway with no tunnel). See `docs/networking/azure-ip-allocations.md`. The network design is drafted. Hub topology and firewall are undecided.

| Doc | Purpose |
|---|---|
| `docs/build-checklist.md` | Current state, next steps, and numbered items by category. Keep it current |
| `docs/tenant-and-subscriptions.md` | Tenant, subscriptions, EA billing, and admin access |
| `docs/naming-and-tagging.md` | Management groups, resource names, and tags |
| `docs/rbac-and-access.md` | `AZ-` groups, role assignments, PIM, and what is still open |
| `docs/guardrails-and-project-roles.md` | Azure Policy baseline (SCP equivalent) and the `ARL-ProjectAdmin` role for Kion projects |
| `terraform/README.md` | Terraform for the foundation, driven by a JSON config. Applied to the live tenant, with remote state |
| `docs/logging-design.md` | Central logging: workspace, locked storage copy, retention, access, ingestion paths, and the silent-source alert. LOG-01 is built |
| `docs/networking/azure-networking-design.md` | Network design, mirrors the AWS design |
| `docs/networking/azure-ip-allocations.md` | Planned VNet and subnet allocations in 10.252.0.0/16 |
| `docs/admin-guide/azure-network-implementation.md` | Step tracker for building it, including the NETM ticket draft |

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
