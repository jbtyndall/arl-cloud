output "workspace_id" {
  description = "Resource ID of the central workspace. Diagnostic settings, policy parameters, and Defender export point here."
  value       = azurerm_log_analytics_workspace.central.id
}

output "workspace_name" {
  description = "Name of the central workspace."
  value       = azurerm_log_analytics_workspace.central.name
}

output "resource_group_name" {
  description = "Resource group that holds the logging resources."
  value       = azurerm_resource_group.logging.name
}

output "log_archive_storage_account_id" {
  description = "Resource ID of the evidence storage account. Diagnostic settings (LOG-04, LOG-05) point here."
  value       = azurerm_storage_account.log_archive.id
}

output "log_archive_storage_account_name" {
  description = "Name of the evidence storage account."
  value       = azurerm_storage_account.log_archive.name
}
