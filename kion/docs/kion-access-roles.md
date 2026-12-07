# Kion access roles

Last updated: 2026-12-07

How a person gets access to AWS GovCloud and Azure Government through Kion, and what to check when it does not work. Everything here was read from the live Kion instance on 2026-12-07 unless it says otherwise.

![Kion access roles](images/kion-access-roles-architecture.png)

The PNG has the editable diagram embedded. Edit `kion-access-roles-architecture.drawio`, or open the PNG in draw.io, then export again. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 1 --embed-diagram -o images/kion-access-roles-architecture.png kion-access-roles-architecture.drawio
```

## How it works

1. **A person belongs to a Kion user group.** The group is mapped to a cloud access role (CAR). The CAR is the only thing that grants access.
2. **The CAR carries the permissions for both clouds.** On the AWS side it lists IAM policies. On the Azure side it lists a Kion Azure role. One CAR can hold both.
3. **Kion creates an IAM role in each AWS account the CAR applies to.** The role name is set when the CAR is created and cannot be changed later. Delete and recreate the CAR to rename it.
4. **Kion creates a role definition in each Azure subscription the CAR applies to.** Kion names it `CT-Managed_AMGmg-platform_R<CAR id>P_P<project id>_ct-role` and assigns it directly to the person. There is no Entra group. The person has to link their Azure account in Kion first (Link to Azure User Account).

A CAR belongs to a project (it applies to that project's accounts) or to an OU (it applies to every account under the OU, including projects added later).

## What exists today

| CAR | Level | Kion groups | AWS IAM role and where | Azure role |
|---|---|---|---|---|
| GlobalAdmin | OU `00 ARL` | `AWS-Global-CloudAdmins` and `cloudtamer-Admins` | `CT-GlobalAdmin` in every account (`AdministratorAccess`) | None, so Azure gets an empty role definition |
| `ProjectAdmin` (id 65) | Project `ITS Shared Services` | `APP-KionCloud-ITSSharedServices-ProjectAdmin` | `CT-ProjectAdmin` in future accounts of the project. Applies to no account yet | `ARL-AZ-ProjectAdmin` (Kion Azure role 901) |
| `SandboxAdmin` (id 64) | Project `ITS Shared Services` | `APP-KionCloud-ITSSharedServices-SandboxAdmin` | `CT-SandboxAdmin` in `ARL-ITS-Sandbox` only | None |

`ProjectAdmin` and `SandboxAdmin` carry the same three AWS policies: `AdministratorAccess`, `ARL-DenyVPCModifications`, and `ARL-RestrictServices`. The OU also holds `SecurityAudit`, `GlobalReadOnly`, and `SecurityAudit-Commercial`. They are not in the diagram.

`ProjectAdmin` has future accounts on, apply to all accounts off, and long-term keys off. No Azure subscription is attached to the project yet, so the Azure half of `ProjectAdmin` has not been exercised.

## What Kion needs in each cloud

| Cloud | What Kion uses | Why |
|---|---|---|
| AWS | `OrganizationAccountAccessRole` in each account | Kion assumes it to create the IAM roles |
| Azure | The Kion app registration with `Owner` on `mg-projects` | Creates subscriptions and writes role definitions in them |
| Azure | `Kion-RoleDefinition-Writer` for the same app registration at `mg-platform` | Kion writes a validation role definition to every subscription it can see when a Kion Azure role is created. Without this, creating a Kion Azure role fails on the platform subscriptions |

Details of the Azure behavior are in `kion-azure-behavior.md`. The `ARL-AZ-ProjectAdmin` permissions are reviewed in `../azure-roles/arl-project-admin.json`. Kion's copy must match that file.

## What a project admin cannot do in Azure

`ARL-AZ-ProjectAdmin` allows everything except changes to networking, policy, locks, role definitions, and diagnostic settings deletion. It also blocks role assignment writes and deletes, because a Kion Azure role cannot carry a condition. The full list and the AWS equivalents are in `../../azure/docs/guardrails-and-project-roles.md`.

## When something does not work

| Symptom | Check |
|---|---|
| Person sees no project or no CAR in Kion | They are not in the Kion user group named in the table above |
| IAM role missing in an AWS account | The CAR's account list (or future accounts) does not include that account. Kion creates the role on its next sync |
| Azure role is empty | The CAR has no Kion Azure role attached. OU CARs such as GlobalAdmin have none, so their Azure role definitions are empty by design |
| Azure role change does not show up | Kion deploys on its next sync after the CAR is saved. Kion has no call to force one |
| Person has no Azure access at all | They have not linked their Azure account in Kion |
| Creating a Kion Azure role fails with a role definition error | `Kion-RoleDefinition-Writer` is missing or not assigned to the Kion app registration at `mg-platform`. Search the `cloudtamer-logs` log group for `"role definition"` (see `kion-azure-behavior.md`) |
| `CT-Managed_*` roles remain after deleting a CAR | Expected. Kion does not remove them from the subscription |

## Not checked

- Whether Kion user group membership is synced from the identity provider or edited by hand in Kion. Confirm before telling anyone how to add a person.
- Whether `CT-ProjectAdmin` and the Azure role deploy correctly to a new account and subscription. That is the second discovery test in `../../azure/docs/build-checklist.md` (KION02).
