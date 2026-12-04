# LOG-04: tenant-level Entra diagnostic setting. One setting sends the same categories to the workspace
# (working copy) and the evidence storage account (WORM copy). The categories come from the config file.
# Writing a tenant diagnostic setting needs Global Administrator (or Security Administrator) active in PIM,
# plus write rights on the workspace and the storage account. It is not a subscription resource, so the
# deleted-setting alert in alerts.tf does not see changes to it (see logging-design.md, decision 7).
resource "azurerm_monitor_aad_diagnostic_setting" "entra" {
  name                       = local.entra.setting_name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.central.id
  storage_account_id         = azurerm_storage_account.log_archive.id

  dynamic "enabled_log" {
    for_each = toset(local.entra.categories)

    content {
      category = enabled_log.value
    }
  }
}
