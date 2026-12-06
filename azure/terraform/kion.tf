resource "azuread_application" "kion" {
  count = local.kion_enabled ? 1 : 0

  display_name     = local.config.kion.app_display_name
  sign_in_audience = "AzureADMyOrg"
  owners           = local.config.kion.owners

  web {
    redirect_uris = ["${local.config.kion.base_url}/api/v3/account/link-azure-callback"]
  }

  # Microsoft Graph permissions required by Kion's "Azure EA Billing Sources" article.
  # IDs were read from this tenant's Graph service principal on 2026-12-02.
  required_resource_access {
    resource_app_id = "00000003-0000-0000-c000-000000000000"

    resource_access {
      id   = "e1fe6dd8-ba31-4d61-89e7-88639da4683d" # User.Read (delegated)
      type = "Scope"
    }
    resource_access {
      id   = "06da0dbc-49e2-44d2-8312-53f166ab848a" # Directory.Read.All (delegated)
      type = "Scope"
    }
    resource_access {
      id   = "df021288-bdef-4463-88db-98f22de89214" # User.Read.All (application)
      type = "Role"
    }
    resource_access {
      id   = "5b567255-7703-4780-807c-7be8301ae99b" # Group.Read.All (application)
      type = "Role"
    }
  }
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

# Reader only, so Kion can cache and attach the platform subscriptions to a Kion project for spend
# reporting. Kion gets no Owner here, which keeps it out of the log archive's role assignments and locks.
resource "azurerm_role_assignment" "kion_platform_reader" {
  count = local.kion_platform_reader_enabled ? 1 : 0

  scope                = local.management_group_ids[local.config.kion.platform_management_group]
  role_definition_name = "Reader"
  principal_id         = azuread_service_principal.kion[0].object_id
  principal_type       = "ServicePrincipal"
}

/**
 * Kion writes a custom role definition to every subscription it can see, both when a Kion Azure Role is
 * created (a validation role) and on every sync (proven in the KION02 test, 2026-12-06). Reader on
 * the platform management group makes those writes fail. This role holds only role definition writes and
 * no role assignment actions, so Kion cannot grant anyone access on the platform subscriptions.
 */
resource "azurerm_role_definition" "kion_role_definition_writer" {
  count = local.kion_platform_reader_enabled ? 1 : 0

  name        = "Kion-RoleDefinition-Writer"
  scope       = local.management_group_ids[local.config.kion.platform_management_group]
  description = "Lets the Kion service principal create, update, and delete custom role definitions. Kion needs this on every subscription it manages to deploy cloud access roles. It grants no role assignments."

  permissions {
    actions = [
      "Microsoft.Authorization/roleDefinitions/read",
      "Microsoft.Authorization/roleDefinitions/write",
      "Microsoft.Authorization/roleDefinitions/delete",
    ]
  }

  assignable_scopes = [local.management_group_ids[local.config.kion.platform_management_group]]
}

resource "azurerm_role_assignment" "kion_platform_role_definition_writer" {
  count = local.kion_platform_reader_enabled ? 1 : 0

  scope              = local.management_group_ids[local.config.kion.platform_management_group]
  role_definition_id = azurerm_role_definition.kion_role_definition_writer[0].role_definition_resource_id
  principal_id       = azuread_service_principal.kion[0].object_id
  principal_type     = "ServicePrincipal"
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
