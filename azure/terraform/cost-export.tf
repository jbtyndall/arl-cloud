resource "azurerm_resource_provider_registration" "cost_management_exports" {
  count    = local.cost_export_enabled ? 1 : 0
  provider = azurerm.cost_export

  name = "Microsoft.CostManagementExports"
}

resource "azurerm_resource_group" "cost_export" {
  count    = local.cost_export_enabled ? 1 : 0
  provider = azurerm.cost_export

  name     = local.config.cost_export.resource_group
  location = local.config.cost_export.location
  tags     = try(local.config.cost_export.tags, {})
}

resource "azurerm_storage_account" "cost_export" {
  count    = local.cost_export_enabled ? 1 : 0
  provider = azurerm.cost_export

  name                            = local.config.cost_export.storage_account
  resource_group_name             = azurerm_resource_group.cost_export[0].name
  location                        = azurerm_resource_group.cost_export[0].location
  account_kind                    = "StorageV2"
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = try(local.config.cost_export.shared_key_access, false)
  tags                            = try(local.config.cost_export.tags, {})

  blob_properties {
    delete_retention_policy {
      days = 30
    }
    container_delete_retention_policy {
      days = 30
    }
  }
}

resource "azurerm_storage_container" "cost_export" {
  count    = local.cost_export_enabled ? 1 : 0
  provider = azurerm.cost_export

  name                  = local.config.cost_export.container
  storage_account_id    = azurerm_storage_account.cost_export[0].id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "kion_cost_export_reader" {
  count    = local.cost_export_enabled ? 1 : 0
  provider = azurerm.cost_export

  scope                = azurerm_storage_container.cost_export[0].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azuread_service_principal.kion[0].object_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "owner_group_cost_export_reader" {
  count    = local.cost_export_enabled && local.cost_export_reader_group != null ? 1 : 0
  provider = azurerm.cost_export

  scope                = azurerm_storage_container.cost_export[0].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azuread_group.this[local.cost_export_reader_group].object_id
  principal_type       = "Group"
}

resource "azapi_resource" "cost_export" {
  count = local.cost_export_enabled ? 1 : 0

  type      = "Microsoft.CostManagement/exports@2023-07-01-preview"
  name      = local.config.cost_export.export_name
  parent_id = local.config.cost_export.billing_account_scope

  schema_validation_enabled = false

  body = {
    properties = {
      format = "Csv"
      schedule = {
        status     = "Active"
        recurrence = "Daily"
        recurrencePeriod = {
          from = local.config.cost_export.export_start_date
          to   = local.config.cost_export.export_end_date
        }
      }
      deliveryInfo = {
        destination = {
          resourceId     = azurerm_storage_account.cost_export[0].id
          container      = azurerm_storage_container.cost_export[0].name
          rootFolderPath = local.config.cost_export.root_folder
        }
      }
      definition = {
        type      = "ActualCost"
        timeframe = "MonthToDate"
        dataSet = {
          granularity = "Daily"
          # Kion's "Azure EA Billing Sources" article requires dataset version 2024-08-01 at billing account scope.
          configuration = {
            dataVersion = "2024-08-01"
          }
        }
      }
    }
  }

  depends_on = [azurerm_resource_provider_registration.cost_management_exports]
}
