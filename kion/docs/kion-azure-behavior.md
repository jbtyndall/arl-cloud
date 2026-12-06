# What Kion Does in Azure Government

Last updated: 2026-12-06

What Kion 3.17.6 does on its own when it creates and manages Azure subscriptions for ARL. Found in the KION02 discovery test on 2026-12-06 with the subscription `arl-its-testproject` (Kion account 79, project 6 "ITS Shared Services", cloud access role `ProjectAdminTest`). Everything below was observed against the live tenant, Kion's API, and Kion's server logs unless it says "not tested." All test objects are removed (see Cleanup).

This is the discovery half of KION02. Confirming that the policy baseline and `ARL-ProjectAdmin` apply to a Kion-created subscription is still open and needs a second run after POL01 to POL11 and KION07 are built.

## New subscription

| Question | Observed |
|---|---|
| Management group | Kion placed the subscription in `mg-projects` on its own. |
| Tags | None applied (KION05). Tags have to come from Azure Policy or from Kion cloud rules, not from Kion's subscription creation. |
| Resource providers | None registered by Kion, including `Microsoft.Security`. |
| Defender security contact | Not set. |
| Standing access | `ss.jbt8` received a standing Owner assignment on the new subscription. |
| Name | Kion's account name matched the subscription name, `arl-its-testproject`. The naming template (KION04) was not exercised and stays open. |

## Cloud access roles in Azure

- A project cloud access role (CAR) creates one custom Azure role definition per CAR, named `CT-Managed_AMGmg-platform_R<id><P|O>_P<project>_ct-role`, in each subscription it applies to. `P` is a project role and `O` is an OU role. `AMGmg-platform` is the primary management group Kion has on record.
- The role is empty (no actions, no notActions) unless the CAR has a Kion Azure Role attached.
- Kion assigns the role directly to the user. It creates no Entra group. The user first links their Azure account in Kion (Link to Azure User Account). The "Could not connect to Kion" message shown during linking was a false error.
- Roles reach subscriptions through "future accounts" on project roles and through OU-inherited roles. The existing AWS-era roles (NetworkAdmin, TestAdmin, RancherProvisioning, GlobalAdmin, and so on) produced empty roles in the test subscription.
- The five stock Kion Azure Roles fail in Azure Government. They reference `Microsoft.ClassicNetwork`, which does not exist there.
- Deleting the CAR and the Kion account did not remove the `CT-Managed_*` roles from the subscription. They went away only with the subscription.

## Custom Kion Azure Roles

A custom Kion Azure Role can carry real permissions. The test role `ARLTestRole` (actions `*`, notActions `Microsoft.Network/virtualNetworks/write` and `/delete`) was deployed to the Azure role `CT-Managed_AMGmg-platform_R62P_P6_ct-role` exactly as entered. The deployment happened on Kion's next sync after the CAR was re-saved. Kion has no API call that forces a sync.

The catch is the scope of the writes:

- Creating a Kion Azure Role runs a validation that writes a role named `Kion Role Validation <n>` with assignable scopes on every subscription Kion can see (five at test time). It needs `Microsoft.Authorization/roleDefinitions/write` on all of them. The sync repeats those writes.
- Kion's service principal has Owner on `mg-projects` and only Reader on `mg-platform`. It therefore cannot write role definitions in `arlpsu-logarchive`, `arlpsu-network`, or `arlpsu-cloudops`, and role creation fails with `The app registration does not have authorization to perform action 'Microsoft.Authorization/roleDefinitions/write'` (logged by Kion's `azuresync` service).
- The Kion payer setting `primary_management_group_azure_id` is `mg-platform`. No UI field or API call changes it.
- The test passed after a temporary custom role with `roleDefinitions/read`, `write`, and `delete` was assigned to Kion's service principal on those three subscriptions. Kion logged no write refusals after the last assignment, and the next sync wrote the role. Refusals on the network subscription were still logged about eight minutes after its assignment was created, which may be role assignment propagation. That was not isolated.
- Not tested: whether Kion can attach an existing custom role (for example one built in Terraform) instead of creating its own copy. No evidence either way.

## Tools and gotchas found along the way

- The Kion API base is `https://kion.arl.psu.edu/api`. See `kion-api.md`.
- Kion's application logs show the exact Azure error and the failing scope. Search CloudWatch log group `cloudtamer-logs` for `"role definition"` and filter on the `azuresync` app. Drop any line containing `code=` (OAuth codes).
- `az role definition delete --name ... --scope ...` printed nothing and did not delete a role definition. `az rest --method delete` on the `roleDefinitions` URL did. Check deletion with `az rest --method get` by ID, because `az role definition list` is cached for minutes.
- `az account subscription cancel` needs an extension that is not installed. `az rest --method post --url "/subscriptions/<id>/providers/Microsoft.Subscription/cancel?api-version=2021-10-01"` cancels a subscription in Azure Government. The subscription then reads `Warned`.

## Cleanup (done 2026-12-06)

Removed and verified by read: the Kion Azure Role `ARLTestRole`, CAR `ProjectAdminTest`, Kion account 79, the `jh.jbt8` Azure account link, three assignments of the temporary Azure role, the temporary role `Temp-Kion-RoleDefinition-Test`, and the test subscription (cancel requested, state `Warned`). Re-check that `arl-its-testproject` reads `Disabled` and note when Azure deletes it.
