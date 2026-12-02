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
