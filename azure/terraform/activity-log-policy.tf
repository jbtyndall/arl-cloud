# LOG-05 / POL-10: send every subscription's Activity Log to the central workspace and the
# evidence storage account. The built-in policy (2465583e-...) only supports a workspace, so this
# is a custom copy of it that adds the storage account. Remediation of existing subscriptions is a
# one-time `az policy remediation create`, see logging-design.md.

resource "azurerm_policy_definition" "activity_log_central" {
  count = local.activity_log_policy_enabled ? 1 : 0

  name                = local.config.activity_log_policy.definition_name
  policy_type         = "Custom"
  mode                = "All"
  display_name        = "Send the Activity Log to the central workspace and archive storage"
  description         = "DeployIfNotExists. Creates one diagnostic setting on each subscription that sends the Activity Log to the central Log Analytics workspace and the evidence storage account. Custom copy of the built-in 2465583e-4e78-4c15-b6be-a36cbc7c8b0f with a storage account added."
  management_group_id = local.management_group_ids[local.config.activity_log_policy.management_group]

  metadata = jsonencode({ category = "Monitoring" })

  parameters = jsonencode({
    effect = {
      type          = "String"
      allowedValues = ["DeployIfNotExists", "Disabled"]
      defaultValue  = "DeployIfNotExists"
      metadata      = { displayName = "Effect" }
    }
    settingName = {
      type     = "String"
      metadata = { displayName = "Diagnostic setting name" }
    }
    logAnalytics = {
      type     = "String"
      metadata = { displayName = "Central Log Analytics workspace resource ID" }
    }
    storageAccountId = {
      type     = "String"
      metadata = { displayName = "Evidence storage account resource ID" }
    }
  })

  policy_rule = jsonencode({
    if = {
      field  = "type"
      equals = "Microsoft.Resources/subscriptions"
    }
    then = {
      effect = "[parameters('effect')]"
      details = {
        type              = "Microsoft.Insights/diagnosticSettings"
        name              = "[parameters('settingName')]"
        deploymentScope   = "Subscription"
        existenceScope    = "Subscription"
        roleDefinitionIds = local.activity_log_policy_role_definition_ids
        existenceCondition = {
          allOf = [
            { field = "Microsoft.Insights/diagnosticSettings/workspaceId", equals = "[parameters('logAnalytics')]" },
            { field = "Microsoft.Insights/diagnosticSettings/storageAccountId", equals = "[parameters('storageAccountId')]" },
          ]
        }
        deployment = {
          location = local.config.activity_log_policy.location
          properties = {
            mode = "incremental"
            parameters = {
              settingName      = { value = "[parameters('settingName')]" }
              logAnalytics     = { value = "[parameters('logAnalytics')]" }
              storageAccountId = { value = "[parameters('storageAccountId')]" }
            }
            template = {
              "$schema"      = "https://schema.management.azure.com/schemas/2018-05-01/subscriptionDeploymentTemplate.json#"
              contentVersion = "1.0.0.0"
              parameters = {
                settingName      = { type = "string" }
                logAnalytics     = { type = "string" }
                storageAccountId = { type = "string" }
              }
              resources = [{
                type       = "Microsoft.Insights/diagnosticSettings"
                apiVersion = "2021-05-01-preview"
                name       = "[parameters('settingName')]"
                properties = {
                  workspaceId      = "[parameters('logAnalytics')]"
                  storageAccountId = "[parameters('storageAccountId')]"
                  logs = [for category in local.config.activity_log_policy.categories : {
                    category = category
                    enabled  = true
                  }]
                }
              }]
            }
          }
        }
      }
    }
  })
}

resource "azurerm_management_group_policy_assignment" "activity_log_central" {
  count = local.activity_log_policy_enabled ? 1 : 0

  name                 = local.config.activity_log_policy.assignment_name
  display_name         = "Activity Log to the central workspace and archive storage"
  management_group_id  = local.management_group_ids[local.config.activity_log_policy.management_group]
  policy_definition_id = azurerm_policy_definition.activity_log_central[0].id
  location             = local.config.activity_log_policy.location

  parameters = jsonencode({
    settingName      = { value = local.config.activity_log_policy.setting_name }
    logAnalytics     = { value = local.config.activity_log_policy.workspace_id }
    storageAccountId = { value = local.config.activity_log_policy.storage_account_id }
  })

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_role_assignment" "activity_log_policy_monitoring_contributor" {
  count = local.activity_log_policy_enabled ? 1 : 0

  scope                            = local.management_group_ids[local.config.activity_log_policy.management_group]
  role_definition_name             = "Monitoring Contributor"
  principal_id                     = azurerm_management_group_policy_assignment.activity_log_central[0].identity[0].principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "activity_log_policy_workspace_contributor" {
  count = local.activity_log_policy_enabled ? 1 : 0

  scope                            = local.config.activity_log_policy.workspace_id
  role_definition_name             = "Log Analytics Contributor"
  principal_id                     = azurerm_management_group_policy_assignment.activity_log_central[0].identity[0].principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}

# Azure checks Microsoft.Storage/storageAccounts/listkeys/action on the destination account when a
# diagnostic setting writes to it, even with shared key access off (proven 2026-12-04, remediation
# failed with LinkedAuthorizationFailed). This role holds only that action so the policy identity
# cannot change the evidence account. The resource group lock blocks deleting this assignment later.
resource "azurerm_role_definition" "log_archive_diagnostic_writer" {
  count = local.activity_log_policy_enabled ? 1 : 0

  name        = "ARL-LogArchive-DiagnosticWriter"
  scope       = local.config.activity_log_policy.storage_account_id
  description = "Lets Azure Policy send diagnostic settings to the log archive storage account. Only the listKeys action Azure checks for the destination."

  permissions {
    actions = ["Microsoft.Storage/storageAccounts/listkeys/action"]
  }

  assignable_scopes = [local.config.activity_log_policy.storage_account_id]
}

resource "azurerm_role_assignment" "activity_log_policy_storage_diagnostic_writer" {
  count = local.activity_log_policy_enabled ? 1 : 0

  scope                            = local.config.activity_log_policy.storage_account_id
  role_definition_id               = azurerm_role_definition.log_archive_diagnostic_writer[0].role_definition_resource_id
  principal_id                     = azurerm_management_group_policy_assignment.activity_log_central[0].identity[0].principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}
