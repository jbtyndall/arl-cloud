# Azure Terraform

Last updated: 2026-12-03

Status: The logging root module (`logging/`) was applied 2026-12-02. The foundation was applied to the live ARL tenant on 2026-12-02. Seventeen existing resources were imported, then Terraform created the Kion app, service principal, secret, Owner on `mg-projects`, and the billing role. With `import_existing` set to `false`, `terraform plan` reports no changes. Terraform 1.17.2. `end_date_relative` on the Kion secret is deprecated and warns on every plan. `timeadd(timestamp())` would show a diff on every plan, so the warning stays until a `time_rotating` resource is worth adding. The state is in a remote `azurerm` backend and holds the Kion secret (see State backend, checklist IAC-03).

Rebuilds the Azure foundation described in `../docs/tenant-and-subscriptions.md` and `../docs/rbac-and-access.md` in any tenant. Every tenant-specific value comes from one JSON file.

## What it builds

| File | Builds |
|---|---|
| `management-groups.tf` | One top management group, its children, and the subscription placement |
| `subscriptions.tf` | Subscriptions created through the EA enrollment account. Existing ones are only placed, not created |
| `groups.tf` | `AZ-` Entra groups |
| `role-assignments.tf` | Group role assignments at a management group, eligible (PIM) or active |
| `tenant-settings.tf` | Default management group and the "require write permission to create management groups" setting |
| `kion.tf` | Kion app registration, service principal, client secret, Owner on the Kion management group, Reader for Kion on the platform management group (`kion.platform_management_group`), and the Enrollment account subscription creator billing role |
| `cost-export.tf` | Billing export for Kion (KION-06): `Microsoft.CostManagementExports` registration, resource group, LRS storage account (Entra only, no public blobs, 30-day soft delete), container, `Storage Blob Data Reader` for the Kion service principal and for the `reader_group` (so the operators can check the export files), and a daily AmortizedCost export at the EA billing account. Uses a second `azurerm` provider (`cost_export`) because the main one is bound to `arl-its`. Applied and verified live 2026-12-02 (export Active, Kion reader role present, `plan` clean) |
| `activity-log-policy.tf` | Activity Log to the central workspace and `starlpsulogarchive` on every subscription (LOG-05, POL-10): custom DeployIfNotExists definition and assignment at `mg-arlpsu`, `Monitoring Contributor` at the management group and `Log Analytics Contributor` on `log-arlpsu` for the assignment identity. Also `ARL-LogArchive-DiagnosticWriter`, a custom role with only `listkeys/action`, on `starlpsulogarchive` for the assignment identity (Azure checks it on the destination). Applied 2026-12-04, settings on all five subscriptions read back live, delivery not yet verified. Existing subscriptions need a remediation task after the apply, and the subscriptions need `Microsoft.Insights` and `Microsoft.PolicyInsights` registered first |

## Logging root module

`logging/` is a separate root module with its own state (`azure-logging.tfstate`, same storage account) and its own `arlpsu.config.json`. It does not touch the foundation state that holds the Kion secret (IAC-08). Design: `../docs/logging-design.md`.

| File | Builds |
|---|---|
| `logging/log-analytics.tf` | Resource group, a CanNotDelete lock on it, and the central workspace `log-arlpsu` (LOG-01) |
| `logging/alerts.tf` | Action group `ag-arlpsu-logging` (email to `azure@arl.psu.edu`) and an Activity Log alert on diagnostic setting deletion |
| `logging/entra-diagnostics.tf` | Tenant-level Entra diagnostic setting `diag-entra-log-arlpsu` to the workspace and `starlpsulogarchive` (LOG-04). Needs Global Administrator active plus Owner on the destinations. Categories are in the logging config (`entra_diagnostics`) |

Run it from `azure/terraform/logging`:

```
terraform init "-backend-config=backend.hcl"
terraform plan -no-color -var config_file=arlpsu.config.json -out=tfplan
terraform apply -no-color tfplan
```

It needs PIM Owner active and the four resource providers registered on `arlpsu-logarchive`. Applied and verified live 2026-12-02 (3 resources for LOG-01, then 2 for the alerts).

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
| `kion` | `enabled`, app name, owner object IDs, the management group that gets Owner, optional `platform_management_group` (gets Reader), secret lifetime in hours, and the billing role definition ID |
| `cost_export` | `enabled`, `subscription_id` and `location` for the storage, resource group, storage account, and container names, `export_name`, `root_folder` (the Kion storage prefix), `shared_key_access`, `reader_group` (optional Entra group that gets Storage Blob Data Reader on the container), `billing_account_scope`, fixed `export_start_date` and `export_end_date`, and `tags`. Needs `kion.enabled` |
| `activity_log_policy` | `enabled`, `management_group` (assignment scope), `definition_name`, `assignment_name`, `setting_name` (the diagnostic setting created on each subscription), `location`, `workspace_id`, `storage_account_id`, and `categories` |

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

## State backend

State lives in an `azurerm` backend: storage account `starlpsutfstateprod`, container `tfstate`, key `azure-foundation.tfstate`, in resource group `rg-arlpsu-tfstate-prod` in `arlpsu-cloudops`. Values are in `backend.hcl` (no secrets). `versions.tf` holds an empty `backend "azurerm" {}` block, so every `init` needs `-backend-config=backend.hcl`.

Status: built and verified 2026-12-02 (checklist IAC-03). State migrated from local, `plan` showed no changes against the remote state, and the local state files were deleted.

| Setting | Value |
|---|---|
| Sign-in | Entra only. Shared key access off, `use_azuread_auth = true` |
| Data access | `Storage Blob Data Contributor` on the container for `AZ-ARLPSU-Owner`. Subscription Owner alone cannot read blobs |
| Network | Public endpoint, no firewall. Private endpoint later (IAC-06) |
| Protection | GRS, TLS 1.2, no anonymous access, blob versioning, 30-day soft delete for blobs and containers, `CanNotDelete` lock |

Set it up once, in PowerShell 7. Activate PIM Owner first.

```
az cloud set --name AzureUSGovernment
az login
pwsh scripts/azure/New-TerraformStateBackend.ps1 -WhatIf
pwsh scripts/azure/New-TerraformStateBackend.ps1
cd azure/terraform
terraform init -migrate-state "-backend-config=backend.hcl"
terraform plan -var config_file=arlpsu.config.json
```

The `plan` must report no changes. `init -migrate-state` empties `terraform.tfstate` but leaves `terraform.tfstate.backup` with the Kion secret in plaintext. Delete the backup once the plan passes.

Troubleshooting:

- **`SubscriptionNotFound` on a subscription you can list.** Found and confirmed 2026-12-02 on `arlpsu-cloudops`: registering the provider cleared the error. A new subscription has most resource providers unregistered, and the first call to one (here `az storage account check-name`) answers `SubscriptionNotFound` instead of saying so. `az account show --subscription` and `az group list` still work, because the first reads a local cache and the second needs no provider. Check with `az provider show --namespace Microsoft.Storage --subscription <id> --query registrationState -o tsv`. Fix with `az provider register --namespace Microsoft.Storage --subscription <id> --wait`. The backend script does this itself. Expect the same for any other new subscription, including ones Kion creates.
- **403 `KeyBasedAuthenticationNotPermitted` on a new storage account during `apply`.** The azurerm provider polls the blob service with a shared key unless told otherwise, and the account has shared keys off. Fixed 2026-12-02 with `storage_use_azuread = true` on the `cost_export` provider. The account is created before the error, so Terraform taints it. Run `terraform untaint 'azurerm_storage_account.cost_export[0]'` before re-applying, or it plans a destroy and recreate.
- **"No positional arguments are expected" from `terraform init` in PowerShell.** PowerShell splits `-backend-config=backend.hcl` at the dot. Quote it: `terraform init "-backend-config=backend.hcl"`. Git Bash does not need the quotes. Also confirm you are in `azure/terraform`.
- **`-o was unexpected at this time` from `az` in PowerShell.** `az` is a `.cmd` file, so `(`, `)`, and `&` in an argument break it. Use JMESPath without parentheses (`[].name`, not `length(@)`).
- **403 on init or plan.** The signed-in account is not in `AZ-ARLPSU-Owner`, or the role assignment has not propagated. Wait a few minutes and retry.
- **"state blob is already locked."** A crashed run left a lease. Confirm nobody is running Terraform, then `terraform force-unlock <lock id>` using the ID in the error.
- **Recover a bad state.** Blob versioning keeps prior versions and soft delete keeps deleted ones for 30 days. Restore the previous version of `azure-foundation.tfstate` in the portal.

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

- **Security exception: shared key access is on for `starlpsucostexports`.** Decided 2026-12-02 (John, option A). The Cost Management export service writes with a shared key, and the API rejects the export (400, "Key-based authentication is currently disabled") when shared keys are off. The account holds only billing CSVs. Kion reads it through Entra (`Storage Blob Data Reader`), not the keys. Anyone with Owner on `arlpsu-cloudops` can read the keys, and the state account stays Entra only. The flag is `cost_export.shared_key_access` in the config. Revisit managed identity delivery for the export if Azure Government supports it, and cover the account with the IAC-06 private endpoint. Expect a NIST 800-171 reviewer to ask about this.

- **The cost export works through the API in Azure Government.** `Microsoft.CostManagement/exports@2023-07-01-preview` at the billing account scope was created and read back on 2026-12-02. A manual run wrote a manifest and a CSV to the container the same day. Kion reading it is not yet verified, because its host cannot reach the endpoint through the AWS egress firewall (checklist KION-06).
- **State holds secrets.** The Kion client secret is in the state file. It belongs in the remote backend below, never in git. Until the migration is done and verified (checklist IAC-03), the state is local.
- **The state storage account is public.** Sign-in is Entra only and shared keys are off, but the endpoint is reachable from the internet. A private endpoint is checklist IAC-06.
- **Subscriptions are protected.** `prevent_destroy` is set and the provider will not cancel subscriptions on destroy. Cancel one by hand.
- **PIM eligibility expires.** Changing `end` in the config replaces the assignment, and `ignore_changes` does not prevent that. Renew before it lapses (checklist IAM-07) and plan carefully.
- **Billing role and settings use `azapi` with schema validation off.** The billing role (`2019-10-01-preview`) and the settings (`2021-04-01`) both worked in Azure Government on 2026-12-02. The billing role was created and read back.
