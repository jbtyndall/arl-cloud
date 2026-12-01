# Azure RBAC and Access

Last updated: 2026-12-01

Status: PARTLY BUILT. The Owner group and its PIM eligibility work. Everything under "Not done yet" is still open. Group naming is in `../../docs/tagging-and-naming.md`. Groups and management groups are in `naming-and-tagging.md`.

## Design

- RBAC inherits down the management group tree and only adds. Assign at the highest scope that fits. `mg-arlpsu` covers every subscription, so there is no group at `mg-platform` and no per-subscription Owner group.
- Admin access goes through groups, not named users, so adding or removing a person is a group membership change.
- Owner is eligible, not standing. Anyone who needs it activates it in PIM for Azure resources. Activation lasts 8 hours by default.
- Tamper protection for logs is locked storage immutability plus delete locks, not RBAC. Owner can undo any RBAC control. Not designed yet.

## What is assigned

| Principal | Role | Scope | Type | Notes |
|---|---|---|---|---|
| `AZ-ARLPSU-Owner` (54514932-7a0c-4d37-9abc-57b7e40321ce) | Owner | `mg-arlpsu` | Eligible, time bound | 2026-12-01 to 2027-12-01 23:27Z. The tenant's PIM policy does not allow permanent eligibility. Assignment ID a446874c-fb53-4ce5-bd69-3db3705fabe4. Conditions tab: "Allow user to assign all roles" |
| ss.jbt8 (8f8286f9-8f02-4622-af30-a76bac7064bb) | User Access Administrator | `/` | Standing | Deliberate. See below |
| 7f35ef5c-41ab-47f5-83ea-619b19316e08 | User Access Administrator | `/` | Standing | Deliberate. Not mapped to a person in this repo. Assumed to be ss.mfw113. **Verify** |
| ss.jbt8 | Owner | `mg-platform`, `mg-projects`, `mg-decommissioned`, and all five subscriptions | Standing | Left over from the build-out. To be removed. See "Not done yet" |

Checked 2026-12-01 by listing assignments at every management group and subscription. The activation test passed: ss.jbt8 activated Owner at `mg-arlpsu` through the group (8 hours, 2026-12-01). Not tested: using that Owner activation to do real work.

### User Access Administrator at the tenant root

Held by two users on purpose during the build-out. It lets them grant themselves any role. Remove both once the build-out is done and the groups hold everything. Trigger: the default management group is set, Kion is connected, and the standing Owner assignments are gone.

### Removed

| Assignment | Removed | Why |
|---|---|---|
| Owner for service principal e2c51ca6-8efe-46e2-82e8-897e05746e45 at the Tenant Root Group (assignment 74592110-7e53-4763-9f0f-0c7b569a9fcb) | 2026-12-01 | The principal no longer existed in the directory, so nothing could use it, but anyone who recreated the principal would have tenant-wide Owner. Created 2025-01-09 by 7f35ef5c, the same date as the deleted "Kion App Registration" app, so it is probably that app's service principal. **Not confirmed.** |
| ss.jbt8's direct eligible Owner at `mg-arlpsu` (129fd238-9302-405d-b3de-f038abbc1e08) | 2026-12-01 | Replaced by the group's eligibility |

## Not done yet

| Item | Detail |
|---|---|
| Remove ss.jbt8's standing Owner | On `mg-platform`, `mg-projects`, `mg-decommissioned`, and the five subscriptions. The group's Owner at `mg-arlpsu` covers them once activated. Remove after one real piece of work is done through an activation |
| Reader group | Assign Reader to `AZ-ARLPSU-Reader` at `mg-arlpsu`. First test that a Reader-only account can query Log Analytics. If not, the log readers need `Log Analytics Reader` as well |
| Default management group | Not set, so a new subscription lands at the tenant root. Target `mg-projects`. The PUT as ss.jbt8 returned AuthorizationFailed for `Microsoft.Management/managementGroups/settings/write`. Try the portal Settings tab, or a temporary Owner at `/`, then the PUT, then remove the Owner. Verify with a GET afterward |
| Kion's Azure RBAC | Assign Kion's service principal (2d4d7561-0c4d-4d51-a1d0-1508141b92b4) Owner on `mg-projects`, directly, before the first Kion subscription. Kion's documentation says the service needs the owner role on the management group it manages. Whether Kion makes Entra groups or assigns users is undocumented. Test with `arl-its-testproject` |
| Splunk and Cortex | Direct role assignments to their service principals, not groups. Not designed. Cortex is not mentioned elsewhere in this repo |
| Log tamper protection | Locked storage immutability (compliance mode, `allowProtectedAppendWrites`), `allowSharedKeyAccess` off, and a CanNotDelete lock on `arlpsu-logarchive`. AWS CloudTrail uses Object Lock COMPLIANCE for 365 days |
| Per-subscription groups | Deferred until someone needs different access on one subscription. Name them `AZ-<Subscription>-<Role>` (see the naming doc) |
| P2 licenses | Every PIM user needs `AAD_PREMIUM_P2`. An outside review said only 6 of 31 `ss.` accounts are licensed. I did not verify that count. Only ss.jbt8 is confirmed. **Verify** each person before adding them to `AZ-ARLPSU-Owner` |

## Renewals

| Item | Expires | Action |
|---|---|---|
| `AZ-ARLPSU-Owner` eligibility on `mg-arlpsu` | 2027-12-01 23:27Z | In PIM, Azure resources, `mg-arlpsu`, Assignments, renew before it lapses. When it lapses, the whole group silently loses Owner |
| Kion Azure Billing Source client secret | 2027-12-01 | Rotate in Entra, then update the Kion billing source |

John has an Outlook reminder on 2027-11-17 (one week of lead time) for both. It is on his calendar only. Add a shared reminder.

## Portal notes

- On 2026-12-01 the Management groups drilldown blade (`ManagmentGroupDrilldownMenuBlade`) failed with "Error displaying your content" once. The role assignment screens worked from the same page afterward. Cause unknown.
- The Conditions tab appears when assigning Owner. Pick "Allow user to assign all roles" so the group's Owner is not restricted.
