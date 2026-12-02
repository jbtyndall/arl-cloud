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
