# Azure Terraform

Last updated: 2026-12-02

Status: `terraform init` and `terraform validate` pass (Terraform 1.17.2, 2026-12-02). `terraform plan` against the live ARL tenant (read-only, empty state) planned 23 resources to add with no errors, so the provider and data calls work in Azure Government. `apply` has not been run, so creation behavior, the two `azapi` resources, and imports are untested. `end_date_relative` on the Kion secret is deprecated and warns on every plan. `timeadd(timestamp())` would show a diff on every plan, so the warning stays until a `time_rotating` resource is worth adding. Items marked **Verify** are guesses about it.

Rebuilds the Azure foundation described in `../docs/tenant-and-subscriptions.md` and `../docs/rbac-and-access.md` in any tenant. Every tenant-specific value comes from one JSON file.

## What it builds

| File | Builds |
|---|---|
| `management-groups.tf` | One top management group, its children, and the subscription placement |
| `subscriptions.tf` | Subscriptions created through the EA enrollment account. Existing ones are only placed, not created |
| `groups.tf` | `AZ-` Entra groups |
| `role-assignments.tf` | Group role assignments at a management group, eligible (PIM) or active |
| `tenant-settings.tf` | Default management group and the "require write permission to create management groups" setting |
| `kion.tf` | Kion app registration, service principal, client secret, Owner on the Kion management group, and the Enrollment account subscription creator billing role |

## Not in Terraform

| Item | Why |
|---|---|
| Tenant, EA enrollment, enrollment accounts | Created in the EA portal |
| Break-glass account, Entra PIM policy | Identity tenant setup, not repeatable |
| Root User Access Administrator and Hierarchy Settings Administrator | Temporary grants for whoever runs Terraform, deliberately not kept in code |
| Removal of the Planet administrator, `arl-hub-sub` assignments | One-time cleanup. See `../docs/rbac-and-access.md` |
| Connecting the billing source in Kion | Done in Kion. Use the `kion_client_id` and `kion_client_secret` outputs |
| Group membership after creation | Terraform seeds `owners` and `members` once, then ignores changes so portal edits are not reverted |

## Config file

Copy `config.example.json` to `config.json` (ignored by git) or point at a committed file with `-var config_file=arlpsu.config.json`. `arlpsu.config.json` holds ARL's current values.

| Key | Meaning |
|---|---|
| `cloud` | `usgovernment` or `public`. Selects the Azure and Entra endpoints (`usgovernmentl4` for Entra) |
| `tenant_id` | Entra tenant |
| `provider_subscription_id` | Subscription the provider signs in against. `null` uses `ARM_SUBSCRIPTION_ID` or the Azure CLI default. A brand-new tenant needs one subscription before the first run |
| `billing.enrollment_account_scope` | Enrollment account that owns new subscriptions and gets the Kion billing role |
| `management_groups` | `top` (one group under the tenant root) and `children`. Two levels only |
| `tenant_settings` | `default_management_group` and `require_authorization_for_group_creation` |
| `subscriptions` | New subscriptions by name, each with a `management_group`, optional `workload` and `tags` |
| `existing_subscriptions` | Subscriptions Terraform only places in a management group (subscription ID required) |
| `groups` | Groups with `description`, `role_assignable`, `owners` and `members` (user object IDs), and `assignments` (`role`, `management_group`, `type` of `eligible` or `active`). Eligible assignments need `start` and `end` in UTC. The tenant policy caps eligibility at one year |
| `kion` | `enabled`, app name, owner object IDs, the management group that gets Owner, secret lifetime in hours, and the billing role definition ID |

## Run it

Bash or PowerShell, from this folder. The signed-in account needs: Owner (or Management Group Contributor plus User Access Administrator) at the tenant root, Hierarchy Settings Administrator at `/` for the settings, Privileged Role Administrator and Group Administrator in Entra for role-assignable groups, and Owner on the enrollment account for subscriptions and the Kion billing role.

```
az cloud set --name AzureUSGovernment
az login
terraform init
terraform plan -var config_file=arlpsu.config.json
terraform apply -var config_file=arlpsu.config.json
terraform output -raw kion_client_secret
```

## Existing tenant (ARL)

Everything in `arlpsu.config.json` already exists. A plain `apply` will fail on duplicates, so import first, or use this only for a fresh tenant. Import IDs:

| Resource | Import ID |
|---|---|
| `azurerm_management_group.top`, `.child["mg-x"]` | `/providers/Microsoft.Management/managementGroups/<name>` |
| `azurerm_subscription.this["name"]` | `/providers/Microsoft.Subscription/aliases/<name>` |
| `azurerm_management_group_subscription_association.this["name"]` | `/providers/Microsoft.Management/managementGroups/<mg>/subscriptions/<subscription id>` |
| `azuread_group.this["name"]` | `/groups/<object id>` |
| `azuread_application.kion[0]`, `azuread_service_principal.kion[0]` | `/applications/<object id>`, `/servicePrincipals/<object id>` |
| `azurerm_role_assignment.kion_owner[0]` | The role assignment's full resource ID |

Not importable or not verified: the client secret (the value is unrecoverable, so Terraform creates a second secret, which doubles as a rotation), the PIM eligible assignment (**Verify** the import ID, or delete it in the portal and let Terraform recreate it), the billing role assignment (its GUID differs from the one created by hand, so remove the old one first or import with `az rest`), and the management group settings (an `azapi_resource` import by resource ID).

## Risks

- **State holds secrets.** The Kion client secret is in the state file. Keep state in a locked-down remote backend (an `azurerm` backend on a storage account in `arlpsu-shared` or `arlpsu-logarchive`), never in git. The backend is not configured yet.
- **Subscriptions are protected.** `prevent_destroy` is set and the provider will not cancel subscriptions on destroy. Cancel one by hand.
- **PIM eligibility expires.** Changing `end` in the config replaces the assignment. Renew before it lapses (checklist IAM-07).
- **Billing role and settings use `azapi` with schema validation off.** **Verify** the API versions and body shape on the first plan.
- **`azurerm_pim_eligible_role_assignment`** and **`azurerm_subscription`** in Azure Government were not tested.
