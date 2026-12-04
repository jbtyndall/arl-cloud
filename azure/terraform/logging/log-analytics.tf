resource "azurerm_resource_group" "logging" {
  name     = local.workspace.resource_group
  location = local.workspace.location
  tags     = local.tags
}

resource "azurerm_management_lock" "logging_resource_group" {
  name       = "lock-cannotdelete-logging"
  scope      = azurerm_resource_group.logging.id
  lock_level = "CanNotDelete"
  notes      = "Central logging workspace. Remove the lock only as part of a documented change. See azure/docs/logging-design.md."

  # Terraform destroys the lock before the resources listed here, and creates it after them. Without this, a
  # replace deletes the lock and its siblings in parallel and Azure rejects the deletes with ScopeLocked.
  depends_on = [
    azurerm_log_analytics_workspace.central,
    azurerm_storage_account.log_archive,
    azurerm_storage_management_policy.log_archive,
    azurerm_monitor_action_group.logging,
    azurerm_monitor_activity_log_alert.diagnostic_setting_deleted,
    azurerm_monitor_scheduled_query_rules_alert_v2.silent_activity_log,
    azurerm_monitor_scheduled_query_rules_alert_v2.silent_entra,
  ]
}

resource "azurerm_log_analytics_workspace" "central" {
  name                = local.workspace.name
  resource_group_name = azurerm_resource_group.logging.name
  location            = azurerm_resource_group.logging.location
  sku                 = "PerGB2018"
  retention_in_days   = local.workspace.interactive_retention_days
  daily_quota_gb      = -1
  tags                = local.tags

  allow_resource_only_permissions = true
  internet_ingestion_enabled      = true
  internet_query_enabled          = true
}
