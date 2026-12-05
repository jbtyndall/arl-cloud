# Management Groups, Kion, and Logging

Last updated: 2026-12-04

This explains how the management group tree, Kion, and central logging fit together, and why the one gap we found (changes made at `mg-arlpsu`) exists. The detailed logging picture is in `logging-architecture.md`. Design reasons are in `logging-design.md`. Status is in `build-checklist.md`.

![Management groups and logging](images/management-groups-and-logging.png)

## The hierarchy at a glance

![Management group hierarchy](images/management-group-hierarchy.png)

Read it top down. Anything assigned on `mg-arlpsu` applies to every subscription below it. Each child group adds what only it needs. Solid boxes are assigned today. Dashed boxes are designed in `guardrails-and-project-roles.md` and not assigned yet. Facts behind the solid boxes: `rbac-and-access.md` (Owner group, Kion roles) and the LOG-05 build record (`dine-activity-log`). Kion creates subscriptions in `mg-projects`, holds Owner there, and holds Reader on `mg-platform` for spend reporting.

## The short version

- **Management groups hold policy and permissions. They do not hold logs.** A management group is a folder. Policy and role assignments made on it flow down to every subscription below it. It has no log of its own that automatically flows anywhere.
- **Logs come from subscriptions.** Each subscription has an Activity Log: what was created, changed, or deleted in it. A diagnostic setting on the subscription sends that log to `log-arlpsu` and `starlpsulogarchive`.
- **One policy puts the setting on every subscription.** `dine-activity-log`, assigned at `mg-arlpsu`, creates `diag-activity-log-arlpsu` on each subscription under it, including new ones Kion creates in `mg-projects`.
- **The gap, only partly closed.** A change made on the management group itself (a role assignment or policy assignment at `mg-arlpsu`) is recorded in the management group's own Activity Log, not in any subscription's. Tested 2026-12-04: a policy assignment written at `mg-arlpsu` at 18:06 UTC appeared in the management group's log and never reached the workspace, while subscription events from the same hour did. The setting `diag-mg-activity-log-arlpsu` on `mg-arlpsu` (built 2026-12-04) sends some of those events to the workspace and the archive. It needed one write after creation, like the others, and in the second test only 2 of 7 management group events arrived. See the LOG-07 build record. Its rows have an empty `SubscriptionId`, so alerts match on the scope instead.

## The tree

| Management group | Subscriptions | Purpose |
|---|---|---|
| `mg-arlpsu` | none directly | Top of the tree. Policy and RBAC for everything go here |
| `mg-platform` | `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops` | Shared services built by hand |
| `mg-projects` | `arl-its`, plus whatever Kion creates | Workloads. This is the default group for new subscriptions |
| `mg-decommissioned` | `arl-hub-sub` | Leaves at LEG-01 |

Source of truth: `tenant-and-subscriptions.md`.

## Where Kion fits

Kion is the subscription factory. It creates a subscription for a project, and the subscription lands in `mg-projects` by default. Policy and RBAC assigned at `mg-arlpsu` then apply with no extra work.

Kion needs nothing logging-specific. Two things still need doing for each new subscription, and both go in KION-02:
1. Register `Microsoft.Insights` and `Microsoft.PolicyInsights`, or the policy cannot evaluate or deploy.
2. After the policy deploys the setting, write it once (portal save or an identical `az rest` PUT). Workspace delivery did not start on any subscription until then (LOG-05 build record).

A Kion project is billing and access. A subscription is what produces logs. Alerts, settings, and policy count per subscription, not per Kion project.

## How this compares with Microsoft's Cloud Adoption Framework

Directional only, from memory of the landing zone guidance. This was not checked against Microsoft's current pages or against Azure Government.

- The tree is a trimmed Azure landing zone layout: one top group, one platform group, one workload group, one decommissioned group. CAF recommends keeping hierarchies shallow.
- CAF splits the platform group into identity, management, and connectivity. With three platform subscriptions that adds nothing.
- CAF's central logging pattern is one workspace, with a policy that deploys diagnostic settings everywhere. That is what LOG-05 does.
- Conclusion: the tree needs no redesign. The gap is a missing setting, not a structural problem.

## The flows in the diagram

| Arrow | What it is | Status |
|---|---|---|
| Entra logs | Tenant diagnostic setting `diag-entra-log-arlpsu` to the workspace and the archive | Built, verified (LOG-04) |
| Activity Log | One setting per subscription, deployed by `dine-activity-log`, to the workspace and the archive | Built, verified (LOG-05) |
| Deploys setting | The policy creating the setting on each subscription | Built |
| Creates subscriptions | Kion adding subscriptions to `mg-projects` | Existing behavior |
| Management group events | Role and policy assignments made at `mg-arlpsu`, sent by `diag-mg-activity-log-arlpsu` | Built 2026-12-04. Delivery is incomplete: 2 of 7 test events arrived in the workspace and archive (LOG-07 build record) |
| Email | Alerts sending through `ag-arlpsu-logging` to `azure@arl.psu.edu` | Built, verified |

## The alerts

- **Silent source** (`alert-logging-silent-activity-log`, `alert-logging-silent-entra`): fire when an expected source sends nothing for 2 days (the five subscriptions) or 1 day (`SigninLogs` and `AuditLogs`). The source list is explicit, so a source that never sent fires too. Verified 2026-12-04: a fake source fired within 10 minutes and the email arrived.
- **Diagnostic setting deleted** (`alert-logging-diagnostic-setting-deleted`): watches `arlpsu-logarchive` only. Azure rejects an Activity Log alert whose scope spans subscriptions (`ScopeIsInvalid`, tested 2026-12-04), so covering the others needs one alert per subscription, ideally deployed by policy. Not built.

## What is open

1. **Alerts on role and policy assignment changes at `mg-arlpsu`.** Blocked. Management group events arrive only partly (2 of 7 in the second test), so an alert could miss a real change. A Microsoft case is to be filed (LOG-07 build record).
2. **Alert policy and delete protection.** A policy that creates the deleted-setting alert on every subscription, and a test of `denyAction` to block diagnostic setting deletes. Follow-up, not built.
3. **LOG-02 immutability policy stays unlocked.** John said do not lock (2026-12-04). Subscription cancellation deletes data regardless, and locking a default policy does not retroactively lock existing blob versions (Microsoft documentation, per an external review, not yet checked by us).
4. **Still to build in LOG-07:** the workspace Resource Health alert and the Entra tenant-setting alert. PIM activation alerting is done through the PIM notification to `azure@` (IAM-10), not a log alert.

## Editing the diagram

Edit `management-groups-and-logging.drawio` or `management-group-hierarchy.drawio`, then export. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/management-groups-and-logging.png management-groups-and-logging.drawio
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/management-group-hierarchy.png management-group-hierarchy.drawio
```
