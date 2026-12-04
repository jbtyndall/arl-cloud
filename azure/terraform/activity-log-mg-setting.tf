# LOG-07: send Activity Log events made at management group scope (role and policy assignments on
# mg-arlpsu) to the central workspace and the evidence storage account. The per-subscription settings
# from activity-log-policy.tf never see these events: they are recorded in the management group's own
# Activity Log. Tested 2026-12-04, see logging-design.md (LOG-07 build record). Subscription events
# already reach the destinations through the policy, so events that appear in both places are
# duplicated. Alerts must match on the event, not count rows.
# Destinations are the same workspace and storage account the policy uses.

resource "azapi_resource" "activity_log_management_group_setting" {
  count = try(local.config.management_group_diagnostics.enabled, false) ? 1 : 0

  type      = "Microsoft.Insights/diagnosticSettings@2021-05-01-preview"
  name      = local.config.management_group_diagnostics.setting_name
  parent_id = local.management_group_ids[local.config.management_group_diagnostics.management_group]

  schema_validation_enabled = false

  body = {
    properties = {
      workspaceId      = local.config.activity_log_policy.workspace_id
      storageAccountId = local.config.activity_log_policy.storage_account_id
      logs = [
        for category in local.config.management_group_diagnostics.categories : {
          category = category
          enabled  = true
        }
      ]
    }
  }
}
