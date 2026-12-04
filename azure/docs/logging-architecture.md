# Azure Central Logging Architecture

Last updated: 2026-12-04

This is the picture of what is built for central logging in Azure Government. Design reasons are in `logging-design.md`. Status of each item is in `build-checklist.md`.

![Central logging architecture](images/logging-architecture.png)

## What the diagram shows

Two kinds of logs flow to one place, the `arlpsu-logarchive` subscription. Each diagnostic setting writes every log to both destinations in the resource group `rg-arlpsu-logarchive`:

- **`log-arlpsu`** (Log Analytics workspace) is for searching, dashboards, and alerts.
- **`starlpsulogarchive`** (Storage account) is the evidence copy. Blobs are write-once for 365 days and are deleted at 548 days.

| Flow | Source | How it is set up | Item |
|---|---|---|---|
| Entra logs | Microsoft Entra ID (tenant level) | One diagnostic setting, `diag-entra-log-arlpsu`, 12 log categories. Built in Terraform in `terraform/logging/entra-diagnostics.tf` | LOG-04 |
| Activity Log | The five subscriptions | One diagnostic setting per subscription, `diag-activity-log-arlpsu`, 8 categories. The policy `dine-activity-log` at `mg-arlpsu` deploys it (DeployIfNotExists). Defined in `terraform/activity-log-policy.tf` | LOG-05, POL-10 |

The Activity Log is one setting per subscription. The management group `mg-arlpsu` also has its own setting, `diag-mg-activity-log-arlpsu` (LOG-07), because changes made at management group scope do not reach the subscription settings. It can duplicate some subscription events (`logging-design.md`, LOG-07 build record).

The alert `alert-logging-diagnostic-setting-deleted` watches for someone deleting a diagnostic setting in `arlpsu-logarchive`. It emails the shared mailbox `azure@arl.psu.edu` through an action group. Settings on other subscriptions have no alert yet (LOG-07).

## What the diagram leaves out

- **Locks and immutability.** `rg-arlpsu-logarchive` has a `CanNotDelete` lock. The storage immutability policy is **unlocked** until LOG-04 and LOG-05 verify that data lands (LOG-02).
- **The policy identity's rights.** The policy's managed identity has `Monitoring Contributor` at `mg-arlpsu`, `Log Analytics Contributor` on the workspace, and the custom role `ARL-LogArchive-DiagnosticWriter` on the storage account.
- **Legacy workspaces.** `arl-hub-sub` still holds the old Entra log workspaces and a legacy `terraformDiagnostics` setting. They stay until LEG-01.
- **Planned items.** Alerts for role and policy changes, silent sources, and retention are LOG-06 and LOG-07.

## Status on 2026-12-04

- Entra logs: delivering to the workspace and the archive (verified 2026-12-04).
- Activity Log to the archive: blobs exist for all five subscriptions.
- Activity Log to the workspace: all five subscriptions have rows (verified 2026-12-04). The workspace side stayed silent until each setting was written to once. See the LOG-05 build record in `logging-design.md`.

## Editing the diagram

The PNG has the editable diagram embedded. Edit `logging-architecture.drawio`, or open the PNG in draw.io, then export again. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/logging-architecture.png logging-architecture.drawio
```

Icons come from draw.io's Azure library (`azure2`). The Entra ID icon is the older Azure Active Directory one, because draw.io has no newer Entra icon.
