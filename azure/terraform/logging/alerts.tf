resource "azurerm_monitor_action_group" "logging" {
  name                = local.alerts.action_group_name
  resource_group_name = azurerm_resource_group.logging.name
  short_name          = local.alerts.short_name
  tags                = local.tags

  email_receiver {
    name                    = "logging-alerts-mailbox"
    email_address           = local.alerts.email
    use_common_alert_schema = true
  }
}

resource "azurerm_monitor_activity_log_alert" "diagnostic_setting_deleted" {
  name                = "alert-logging-diagnostic-setting-deleted"
  resource_group_name = azurerm_resource_group.logging.name
  location            = "global"
  scopes              = ["/subscriptions/${local.config.subscription_id}"]
  description         = "A diagnostic setting was deleted in arlpsu-logarchive, so a log source may have stopped sending. Find who deleted it in the Activity Log, recreate the setting, and confirm data is arriving. Runbook: azure/docs/logging-design.md, decision 7."
  tags                = local.tags

  criteria {
    category       = "Administrative"
    operation_name = "Microsoft.Insights/diagnosticSettings/delete"
  }

  action {
    action_group_id = azurerm_monitor_action_group.logging.id
  }
}
