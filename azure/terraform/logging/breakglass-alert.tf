# Break-glass sign-in alert (IAM-11). Any sign-in attempt by a listed account, successful or not, sends mail.
# Accounts are listed in config under alerts.breakglass_account_object_ids. See logging-design.md, IAM-11 record.

locals {
  breakglass_object_ids = concat(local.alerts.breakglass_account_object_ids, var.breakglass_test_object_id == "" ? [] : [var.breakglass_test_object_id])

  breakglass_signin_query = <<-KQL
    union SigninLogs, AADNonInteractiveUserSignInLogs
    | where UserId in (${join(", ", [for id in local.breakglass_object_ids : "\"${id}\""])})
    | project TimeGenerated, UserPrincipalName, ResultType, ResultDescription, IPAddress, AppDisplayName, ConditionalAccessStatus, CorrelationId
  KQL
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "breakglass_signin" {
  name                 = "alert-logging-breakglass-signin"
  resource_group_name  = azurerm_resource_group.logging.name
  location             = azurerm_resource_group.logging.location
  display_name         = "Break-glass account sign-in"
  description          = "There was sign-in activity on the break-glass account."
  severity             = 0
  enabled              = true
  scopes               = [azurerm_log_analytics_workspace.central.id]
  evaluation_frequency = "PT5M"
  window_duration      = "PT30M"
  tags                 = local.tags

  auto_mitigation_enabled           = false
  mute_actions_after_alert_duration = "PT30M"

  criteria {
    query                   = local.breakglass_signin_query
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0

    dimension {
      name     = "UserPrincipalName"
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
