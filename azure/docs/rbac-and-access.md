# Azure RBAC and Access

Last updated: 2026-12-03

Status: PARTLY BUILT. The Owner group and its PIM eligibility work. Everything under "Not done yet" is still open. Group naming is in `../../docs/tagging-and-naming.md`. Groups and management groups are in `naming-and-tagging.md`.

## Design

- RBAC inherits down the management group tree and only adds. Assign at the highest scope that fits. `mg-arlpsu` covers every subscription, so there is no group at `mg-platform` and no per-subscription Owner group.
- Admin access goes through groups, not named users, so adding or removing a person is a group membership change.
- Owner is eligible, not standing. Anyone who needs it activates it in PIM for Azure resources. Activation lasts 8 hours by default.
- Tamper protection for logs is locked storage immutability plus delete locks, not RBAC. Owner can undo any RBAC control. Designed in `logging-design.md`. The workspace and its CanNotDelete lock are built (LOG-01). The storage copy is LOG-02.

## What is assigned

| Principal | Role | Scope | Type | Notes |
|---|---|---|---|---|
| `AZ-ARLPSU-Owner` (54514932-7a0c-4d37-9abc-57b7e40321ce) | Owner | `mg-arlpsu` | Eligible, time bound | 2026-12-01 to 2027-12-01 23:27Z. The tenant's PIM policy does not allow permanent eligibility. Assignment ID a446874c-fb53-4ce5-bd69-3db3705fabe4. Conditions tab: "Allow user to assign all roles" |
| ss.jbt8 (8f8286f9-8f02-4622-af30-a76bac7064bb) | User Access Administrator | `/` | Standing | Deliberate. See below |
| ss.mfw113 (7f35ef5c-41ab-47f5-83ea-619b19316e08) | User Access Administrator | `/` | Standing | Deliberate. Name confirmed by `Get-AzureRbacState.ps1` on 2026-12-01 |
| ss.mfw113 | Owner | `arl-hub-sub` (aac7a51a-c879-4ea1-b186-ccf3f81cd4a1) | Standing | Legacy. Goes away with the `arl-hub-sub` teardown |
| ss.jbt8 | Owner | `arl-hub-sub` | Standing | Legacy, created 2025-07-02. Goes away with the `arl-hub-sub` teardown |
| Kion Azure Billing Source service principal (6e209841-91ba-49c1-a7eb-a89bd5550ac7) | Owner | `mg-projects` | Standing, direct | Assigned 2026-12-02 by Terraform (assignment d82fa40f-594f-49aa-66bb-0bc16033f385), replacing the hand-built one from 2026-12-01. Not tested with a real Kion subscription |

Run `scripts/azure/Get-AzureRbacState.ps1` to see the live state. It is read-only and exits 1 while any finding exists. A role activated through PIM is logged as `ACTIVATED` and not flagged. On 2026-12-01 the findings were the two root User Access Administrator entries and the two Owners on `arl-hub-sub`.

Checked 2026-12-01 by listing assignments at every management group and subscription. The activation works for real work: with ss.jbt8's standing Owner assignments removed, the Kion Owner assignment and the removal of seven standing Owner assignments all went through the `AZ-ARLPSU-Owner` activation. The activation lasts 8 hours.

### User Access Administrator at the tenant root

Held by two users on purpose during the build-out. It lets them grant themselves any role, at any scope, with no PIM, approval, or expiry. Remove both now (IAM-06). The earlier trigger (after KION-02) ties the removal to a NETM ticket for no reason. Nothing needs it standing:

- Any Global Administrator can get User Access Administrator at `/` when needed: activate Global Administrator in PIM, then Entra ID, Properties, "Access management for Azure resources", Yes. That creates the root assignment. Set it back to No when done, which removes it. Entra logs both changes in the audit log.
- Day-to-day work at `mg-arlpsu` and below already goes through the `AZ-ARLPSU-Owner` activation.

After removal, the audit script should report only the two `arl-hub-sub` Owners.

### Removed

| Assignment | Removed | Why |
|---|---|---|
| Owner for service principal e2c51ca6-8efe-46e2-82e8-897e05746e45 at the Tenant Root Group (assignment 74592110-7e53-4763-9f0f-0c7b569a9fcb) | 2026-12-01 | The principal no longer existed in the directory, so nothing could use it, but anyone who recreated the principal would have tenant-wide Owner. Created 2025-01-09 by 7f35ef5c, the same date as the deleted "Kion App Registration" app, so it is probably that app's service principal. **Not confirmed.** |
| ss.jbt8's direct eligible Owner at `mg-arlpsu` (129fd238-9302-405d-b3de-f038abbc1e08) | 2026-12-01 | Replaced by the group's eligibility |
| ss.jbt8's standing Owner at `mg-platform`, `mg-projects`, `mg-decommissioned`, and `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops`, `arl-its` | 2026-12-01 | Left over from the build-out. The group's activation at `mg-arlpsu` covers them. Removed through that activation |
| Hierarchy Settings Administrator for ss.jbt8 at `/` (023c2854-7ee4-43b8-80c7-bd037764e3cf) | 2026-12-01 | Temporary, for the tenant settings change |

## PIM settings for Owner at `mg-arlpsu`

Not yet recorded. Read them in PIM, Azure resources, `mg-arlpsu`, Settings, Owner, and record them here (IAM-10). Target:

| Setting | Target | Why |
|---|---|---|
| Activation maximum | 4 hours | Matches the AWS SSO session. 8 hours of Owner on everything is more than a work block needs |
| Require MFA on activation | On | |
| Require justification | On | The justification lands in the Entra audit log |
| Require approval | On, approvers are the other members of the group | With only ss.jbt8 in the group today, this waits on a second member (IAM-12). Self-approval is not allowed |
| Notify on activation | A team mailbox, not a person | Someone besides the activator should know Owner went live. **Set 2026-12-05:** `azure@arl.psu.edu` is an additional recipient on the activation alert, in `terraform/pim-owner-notification.tf`. Verified by a real activation |
| Assignment condition | Restrict the roles Owner can grant: block Owner, User Access Administrator, and Role Based Access Control Administrator | Today the condition is "Allow user to assign all roles". Granting those three should be rare and go through Global Administrator elevation, which is logged |

**Verify** that the restricted condition still lets the group do everything Terraform does, in particular the Kion Owner assignment on `mg-projects`. If it blocks that, Owner grants go through the elevation path above.

## People

Only ss.jbt8 is in `AZ-ARLPSU-Owner`, owns the Kion app, holds the enrollment account behind every subscription, and appears in the `Owner` tag. The SysAdmin team, who will operate this, has no Azure access. Fix, tracked as IAM-12, KION-03, and IAM-04:

- Add ss.mfw113 to `AZ-ARLPSU-Owner` after the P2 check (IAM-05). That also makes PIM approval possible.
- Add a second owner to the Kion app.
- Put the SysAdmins in `AZ-ARLPSU-Reader`.
- Tag subscriptions with the owning team, not a person (IAC-04).
- Membership is ignored by Terraform (`ignore_changes = [owners, members]`), so nothing reviews it. Set up an Entra access review for `AZ-ARLPSU-Owner`, quarterly (IAM-13). **Verify** that the tenant's licenses include access reviews.

## Not done yet

| Item | Detail |
|---|---|
| Reader group | Assign Reader to `AZ-ARLPSU-Reader` at `mg-arlpsu`. First test that a Reader-only account can query Log Analytics. If not, the log readers need `Log Analytics Reader` as well |
| Test Kion's Azure RBAC | The Owner assignment on `mg-projects` is in place. Whether Kion makes Entra groups or assigns users is undocumented. Test with `arl-its-testproject`. The project role (`ARL-ProjectAdmin`) is designed in `guardrails-and-project-roles.md` |
| Splunk and Cortex | Direct role assignments to their service principals, not groups. LOG-03 chooses the mechanism. On AWS neither is read-only, because both consume SQS queues (see `logging-design.md`) |
| Log tamper protection | Locked storage immutability (compliance mode, `allowProtectedAppendWrites`), `allowSharedKeyAccess` off, and a CanNotDelete lock on `arlpsu-logarchive`. AWS CloudTrail uses Object Lock COMPLIANCE for 365 days |
| Per-subscription groups | Deferred until someone needs different access on one subscription. Name them `AZ-<Subscription>-<Role>` (see the naming doc) |
| P2 licenses | Every PIM user needs `AAD_PREMIUM_P2`. An outside review said only 6 of 31 `ss.` accounts are licensed. I did not verify that count. Only ss.jbt8 is confirmed. **Verify** each person before adding them to `AZ-ARLPSU-Owner` |

## Renewals

| Item | Expires | Action |
|---|---|---|
| `AZ-ARLPSU-Owner` eligibility on `mg-arlpsu` | 2027-12-01 23:27Z | In PIM, Azure resources, `mg-arlpsu`, Assignments, renew before it lapses. When it lapses, the whole group silently loses Owner |
| Kion Azure Billing Source client secret | 2027-12-01 | Rotate in Entra, then update the Kion billing source |

John has an Outlook reminder on 2027-11-17 (one week of lead time) for both. It is on his calendar only. Add a shared reminder.

## How this was built

Commands recovered from the session transcript on 2026-12-01. Bash syntax (Git Bash). The `az rest` calls here are fine for a fixed URL. URLs with `&` or `( )` break in PowerShell and cmd because `az` is a `.cmd` file, so `scripts/azure/Get-AzureRbacState.ps1` uses `Invoke-RestMethod` with a bearer token instead. Sign in first with `az cloud set --name AzureUSGovernment` and `az login`.

Subscriptions (EA enrollment account 414493). Run once per name: `arl-its`, `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops`.

```
az rest --method put --url "https://management.usgovcloudapi.net/providers/Microsoft.Subscription/aliases/<name>?api-version=2021-10-01" --body '{"properties":{"displayName":"<name>","workload":"Production","billingScope":"/providers/Microsoft.Billing/billingAccounts/5373722/enrollmentAccounts/414493"}}'
```

Management groups:

```
az account management-group create --name mg-arlpsu --display-name mg-arlpsu --parent a704ffbf-6752-4e15-9863-d25c5b90b2d1
az account management-group create --name <mg-platform|mg-projects|mg-decommissioned> --display-name <same> --parent mg-arlpsu
az account management-group subscription add --name <management group> --subscription <subscription id>
```

If the subscription add says "Subscription not found in the current context", run `az account list --refresh` and retry.

Kion billing role on the enrollment account, and removal of the Planet administrator (billing role assignment `a788f077-a433-4fd2-8dc0-b98a500d4290`):

```
az rest --method put --url "https://management.usgovcloudapi.net/providers/Microsoft.Billing/billingAccounts/5373722/enrollmentAccounts/414493/billingRoleAssignments/<new guid>?api-version=2019-10-01-preview" --body '{"properties":{"principalId":"<service principal object id>","principalTenantId":"a704ffbf-6752-4e15-9863-d25c5b90b2d1","roleDefinitionId":"/providers/Microsoft.Billing/billingAccounts/5373722/enrollmentAccounts/414493/billingRoleDefinitions/a0bcee42-bf30-4d1b-926a-48d21664ef71"}}'
az rest --method delete --url "https://management.usgovcloudapi.net/providers/Microsoft.Billing/billingAccounts/5373722/billingRoleAssignments/a788f077-a433-4fd2-8dc0-b98a500d4290?api-version=2019-10-01-preview"
```

Groups (Graph). Replace `<id>` with the creator's user object ID. `isAssignableToRole` can only be set at creation. The first Owner group was created without it, so it was deleted (soft-deleted for 30 days) and recreated:

```
az rest --method post --url https://graph.microsoft.us/v1.0/groups --body '{"displayName":"AZ-ARLPSU-Owner","description":"Owner on management group mg-arlpsu and every subscription below it.","mailEnabled":false,"mailNickname":"AZARLPSUOwner","securityEnabled":true,"isAssignableToRole":true,"owners@odata.bind":["https://graph.microsoft.us/v1.0/users/<id>"],"members@odata.bind":["https://graph.microsoft.us/v1.0/users/<id>"]}'
az rest --method post --url https://graph.microsoft.us/v1.0/groups --body '{"displayName":"AZ-ARLPSU-Reader","description":"Reader on management group mg-arlpsu and every subscription below it.","mailEnabled":false,"mailNickname":"AZARLPSUReader","securityEnabled":true,"owners@odata.bind":["https://graph.microsoft.us/v1.0/users/<id>"]}'
```

Eligible Owner for the group: portal only. `mg-arlpsu`, Access control (IAM), Add role assignment, Owner, select `AZ-ARLPSU-Owner`, Conditions "Allow user to assign all roles", Assignment type Eligible, time bound one year. A REST version was drafted and never run.

Dangling Owner cleanup. `az role assignment delete --ids` fails at management group scope with MissingSubscription, so use REST:

```
az rest --method delete --url "https://management.usgovcloudapi.net/providers/Microsoft.Management/managementGroups/a704ffbf-6752-4e15-9863-d25c5b90b2d1/providers/Microsoft.Authorization/roleAssignments/74592110-7e53-4763-9f0f-0c7b569a9fcb?api-version=2022-04-01"
```

Default management group. The PUT returned AuthorizationFailed as ss.jbt8, and the portal gave the same error. User Access Administrator at `/` does not include `settings/write`. The fix was a temporary Hierarchy Settings Administrator grant at `/`. In Git Bash, `--scope /` is rewritten into a Windows path and fails with MissingSubscription, so set `MSYS_NO_PATHCONV=1`. The portal change worked after the grant. `az role assignment delete --scope /` reported "No matched assignments" even though the grant existed, so remove it by ID with REST, as below. The tenant settings are in `tenant-and-subscriptions.md`.

```
MSYS_NO_PATHCONV=1 az role assignment create --assignee-object-id <your object id> --assignee-principal-type User --role 350f8d15-c687-4448-8ae1-157740a3936d --scope /
az rest --method delete --url "https://management.usgovcloudapi.net/providers/Microsoft.Authorization/roleAssignments/<assignment id from the create output>?api-version=2022-04-01"
az rest --method put --url "https://management.usgovcloudapi.net/providers/Microsoft.Management/managementGroups/a704ffbf-6752-4e15-9863-d25c5b90b2d1/settings/default?api-version=2021-04-01" --body '{"properties":{"defaultManagementGroup":"/providers/Microsoft.Management/managementGroups/mg-projects"}}'
```

## Portal notes

- On 2026-12-01 the Management groups drilldown blade (`ManagmentGroupDrilldownMenuBlade`) failed with "Error displaying your content" once. The role assignment screens worked from the same page afterward. Cause unknown.
- The Conditions tab appears when assigning Owner. "Allow user to assign all roles" was picked on 2026-12-01. IAM-10 changes it to restrict Owner, User Access Administrator, and Role Based Access Control Administrator.
