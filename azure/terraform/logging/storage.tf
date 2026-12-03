# Evidence copy of the audit logs (LOG-02). Design and test results: azure/docs/logging-design.md decision 2.
#
# Protection is an account-level, version-level immutability policy, not per-container policies. Diagnostic
# settings create their own containers (insights-activity-logs, insights-logs-<category>), and an account-level
# policy covers containers nobody planned for. Tested in Azure Government 2026-12-03.
#
# Locking is permanent. immutability_state stays "Unlocked" until LOG-04 and LOG-05 are verified feeding this
# account. Do not change it to "Locked" without John's approval.
resource "azurerm_storage_account" "log_archive" {
  name                = local.storage.name
  resource_group_name = azurerm_resource_group.logging.name
  location            = azurerm_resource_group.logging.location
  tags                = local.tags

  account_kind             = "StorageV2"
  account_tier             = "Standard"
  account_replication_type = local.storage.replication_type

  min_tls_version                  = "TLS1_2"
  https_traffic_only_enabled       = true
  allow_nested_items_to_be_public  = false
  shared_access_key_enabled        = false
  default_to_oauth_authentication  = true
  cross_tenant_replication_enabled = false

  # Open endpoint, Entra-only access. Deny-by-default needs the private endpoint work from the network build (IAC-06).
  public_network_access_enabled = true

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = local.storage.soft_delete_days
    }
  }

  immutability_policy {
    state                         = local.storage.immutability_state
    period_since_creation_in_days = local.storage.retention_days
    allow_protected_append_writes = true
  }
}

# Append blobs cannot be tiered (tested 2026-12-03, InvalidBlobType), so unlike AWS there is no move to a cool tier.
# The rule only deletes, after the locked retention has ended.
resource "azurerm_storage_management_policy" "log_archive" {
  storage_account_id = azurerm_storage_account.log_archive.id

  rule {
    name    = "delete-after-total-retention"
    enabled = true

    filters {
      blob_types = ["appendBlob", "blockBlob"]
    }

    actions {
      base_blob {
        delete_after_days_since_creation_greater_than = local.storage.delete_after_days
      }
      version {
        delete_after_days_since_creation = local.storage.delete_after_days
      }
    }
  }
}
