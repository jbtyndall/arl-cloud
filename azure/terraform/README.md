# Azure Terraform

Last updated: 2026-12-02

Status: Applied to the live ARL tenant on 2026-12-02. Seventeen existing resources were imported, then Terraform created the Kion app, service principal, secret, Owner on `mg-projects`, and the billing role. With `import_existing` set to `false`, `terraform plan` reports no changes. Terraform 1.17.2. `end_date_relative` on the Kion secret is deprecated and warns on every plan. `timeadd(timestamp())` would show a diff on every plan, so the warning stays until a `time_rotating` resource is worth adding. The state is local and holds the Kion secret (checklist IAC-03).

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
| `import_existing` | `true` makes `imports.tf` import resources that already exist (needs `subscription_id` on subscriptions and `object_id` on groups). Set it back to `false` once they are in state. Default `false` |
| `tenant_id` | Entra tenant |
| `provider_subscription_id` | Subscription the provider signs in against. `null` uses `ARM_SUBSCRIPTION_ID` or the Azure CLI default. A brand-new tenant needs one subscription before the first run |
| `billing.enrollment_account_scope` | Enrollment account that owns new subscriptions and gets the Kion billing role |
| `management_groups` | `top` (one group under the tenant root) and `children`. Two levels only |
| `tenant_settings` | `default_management_group` and `require_authorization_for_group_creation` |
| `subscriptions` | New subscriptions by name, each with a `management_group`, optional `subscription_id` (for import), `tags`, and `workload`. Leave `workload` out for imported subscriptions, because the provider cannot read it back and a mismatch forces a replacement |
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

- When the shell cannot answer a prompt (for example a `!` command in Claude Code), `apply` fails with "error asking for approval: EOF". Add `-auto-approve -no-color`.
- A 401 from the Entra provider after a long session is Continuous Access Evaluation. Run `az logout` then `az login`.
- Changing the tenant settings through Terraform needs elevated access at the tenant root. The settings resource ignores changes to its body, so edit the config, taint `azapi_resource.management_group_settings`, and apply while elevated.

## Existing tenant (ARL)

Everything in `arlpsu.config.json` existed before Terraform. `imports.tf` holds `import {}` blocks gated by `import_existing`, so a plan shows exactly what will be adopted. Done for ARL on 2026-12-02, so `import_existing` is `false` now. The blocks do nothing when it is `false`.

| Resource | Import ID |
|---|---|
| `azurerm_management_group.top`, `.child["mg-x"]` | `/providers/Microsoft.Management/managementGroups/<name>` |
| `azurerm_subscription.this["name"]` | `/providers/Microsoft.Subscription/aliases/<name>` |
| `azurerm_management_group_subscription_association.this["name"]` | `/providers/Microsoft.Management/managementGroups/<mg>/subscriptions/<subscription id>` |
| `azuread_group.this["name"]` | `/groups/<object id>` |
| `azurerm_pim_eligible_role_assignment.this[...]` | `<scope>\|<role definition id>\|<principal object id>` |
| `azapi_resource.management_group_settings` | `/providers/Microsoft.Management/managementGroups/<tenant id>/settings/default?api-version=2021-04-01` |

Decisions and quirks from the import:

- **Kion was rebuilt, not imported.** The secret value cannot be recovered, so Terraform created a new app, service principal, secret, Owner assignment, and billing role. The hand-built ones were deleted.
- **`azurerm_subscription` ignores `billing_scope_id` and `workload`.** The provider does not read them back on import. `ignore_changes` does not stop a provider-forced replacement, so config and state must agree: leave `workload` null for imported subscriptions.
- **The PIM eligible assignment ignores `justification` and `start_date_time`.** The live one came from the portal with a different justification and a start time the API rewrites. A replacement would delete the working Owner eligibility, which is a lockout risk.
- **The tenant settings ignore `body` and `schema_validation_enabled`.** The API accepts the full management group path but returns the bare name, so the body would differ on every plan. The flag is a provider-side value an import leaves as `true`, and applying it needs a write at the tenant root.
- **Tags on imported subscriptions** (`created-by`, `owner`) are in the config so the plan matches. They do not follow the naming standard yet.

## Risks

- **State holds secrets.** The Kion client secret is in the state file. Keep state in a locked-down remote backend (an `azurerm` backend on a storage account in `arlpsu-shared` or `arlpsu-logarchive`), never in git. The backend is not configured yet.
- **Subscriptions are protected.** `prevent_destroy` is set and the provider will not cancel subscriptions on destroy. Cancel one by hand.
- **PIM eligibility expires.** Changing `end` in the config replaces the assignment, and `ignore_changes` does not prevent that. Renew before it lapses (checklist IAM-07) and plan carefully.
- **Billing role and settings use `azapi` with schema validation off.** The billing role (`2019-10-01-preview`) and the settings (`2021-04-01`) both worked in Azure Government on 2026-12-02. The billing role was created and read back.
