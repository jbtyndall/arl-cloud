resource "azuread_application" "kion" {
  count = local.kion_enabled ? 1 : 0

  display_name     = local.config.kion.app_display_name
  sign_in_audience = "AzureADMyOrg"
  owners           = local.config.kion.owners
}

resource "azuread_service_principal" "kion" {
  count = local.kion_enabled ? 1 : 0

  client_id = azuread_application.kion[0].client_id
  owners    = local.config.kion.owners
}

resource "azuread_application_password" "kion" {
  count = local.kion_enabled ? 1 : 0

  application_id    = azuread_application.kion[0].id
  display_name      = "Kion billing source"
  end_date_relative = "${try(local.config.kion.secret_valid_hours, 8760)}h"
}

resource "azurerm_role_assignment" "kion_owner" {
  count = local.kion_enabled ? 1 : 0

  scope                = local.management_group_ids[local.config.kion.management_group]
  role_definition_name = "Owner"
  principal_id         = azuread_service_principal.kion[0].object_id
  principal_type       = "ServicePrincipal"
}

resource "azapi_resource" "kion_billing_role" {
  count = local.kion_enabled ? 1 : 0

  type      = "Microsoft.Billing/billingAccounts/enrollmentAccounts/billingRoleAssignments@2019-10-01-preview"
  name      = uuidv5("url", "${azuread_service_principal.kion[0].object_id}|${local.config.billing.enrollment_account_scope}")
  parent_id = local.config.billing.enrollment_account_scope

  schema_validation_enabled = false

  body = {
    properties = {
      principalId       = azuread_service_principal.kion[0].object_id
      principalTenantId = local.config.tenant_id
      roleDefinitionId  = "${local.config.billing.enrollment_account_scope}/billingRoleDefinitions/${local.config.kion.billing_role_definition_id}"
    }
  }
}
