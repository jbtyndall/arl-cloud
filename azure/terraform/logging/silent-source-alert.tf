# Silent-source alerts (LOG-07). Each rule lists the sources it expects and fires for any source with no rows in the
# lookback window, including a source that never sent. The window is the threshold. See logging-design.md, decision 7.

locals {
  activity_log_expected_sources = join(", ", [for name, subscription_id in local.alerts.monitored_subscriptions : "\"${subscription_id}\", \"${name}\""])

  entra_expected_sources = join(", ", [for name in concat(["SigninLogs", "AuditLogs"], var.silent_source_test_name == "" ? [] : [var.silent_source_test_name]) : "\"${name}\""])

  silent_activity_log_query = <<-KQL
    datatable(SubscriptionId: string, Source: string) [${local.activity_log_expected_sources}]
    | join kind=leftanti (AzureActivity | summarize by SubscriptionId) on SubscriptionId
    | project Source, SubscriptionId
  KQL

  silent_entra_query = <<-KQL
    datatable(Source: string) [${local.entra_expected_sources}]
    | join kind=leftanti (union withsource=Source SigninLogs, AuditLogs | summarize by Source) on Source
    | project Source
  KQL
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "silent_activity_log" {
  name                 = "alert-logging-silent-activity-log"
  resource_group_name  = azurerm_resource_group.logging.name
  location             = azurerm_resource_group.logging.location
  display_name         = "Activity Log source silent"
  description          = "A monitored subscription has sent no Activity Log rows to log-arlpsu in ${local.alerts.silent_source_activity_log_days} day(s). Check its diagnostic setting (diag-activity-log-arlpsu), then write the setting once (portal save or an identical az rest PUT) and confirm rows. Quiet subscriptions can trip this, so tune the threshold from real gaps. Runbook: azure/docs/logging-design.md, decision 7."
  severity             = 2
  enabled              = true
  scopes               = [azurerm_log_analytics_workspace.central.id]
  evaluation_frequency = "PT1H"
  window_duration      = "P${local.alerts.silent_source_activity_log_days}D"
  tags                 = local.tags

  auto_mitigation_enabled = true

  criteria {
    query                   = local.silent_activity_log_query
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0

    dimension {
      name     = "Source"
      operator = "Include"
      values   = ["*"]
    }

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.logging.id]
  }
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "silent_entra" {
  name                 = "alert-logging-silent-entra"
  resource_group_name  = azurerm_resource_group.logging.name
  location             = azurerm_resource_group.logging.location
  display_name         = "Entra log source silent"
  description          = "SigninLogs or AuditLogs has sent no rows to log-arlpsu in ${local.alerts.silent_source_entra_days} day(s). Check the Entra diagnostic setting (diag-entra-log-arlpsu) in Entra ID, Diagnostic settings, then write it once and confirm rows. Quiet weekends can trip this. Runbook: azure/docs/logging-design.md, decision 7."
  severity             = 2
  enabled              = true
  scopes               = [azurerm_log_analytics_workspace.central.id]
  evaluation_frequency = "PT1H"
  window_duration      = "P${local.alerts.silent_source_entra_days}D"
  tags                 = local.tags

  auto_mitigation_enabled = true

  criteria {
    query                   = local.silent_entra_query
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0

    dimension {
      name     = "Source"
      operator = "Include"
      values   = ["*"]
    }

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.logging.id]
  }
}
