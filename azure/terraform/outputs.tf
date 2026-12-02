output "management_group_ids" {
  description = "Management group name to resource ID."
  value       = local.management_group_ids
}

output "subscription_ids" {
  description = "Subscription name to subscription ID, including pre-existing subscriptions listed in the config."
  value       = local.subscription_ids
}

output "group_object_ids" {
  description = "Entra group name to object ID."
  value       = { for name, group in azuread_group.this : name => group.object_id }
}

output "kion_client_id" {
  description = "Application (client) ID to enter in the Kion billing source."
  value       = local.kion_enabled ? azuread_application.kion[0].client_id : null
}

output "kion_service_principal_object_id" {
  description = "Object ID of the Kion service principal."
  value       = local.kion_enabled ? azuread_service_principal.kion[0].object_id : null
}

output "kion_client_secret" {
  description = "Kion billing source client secret. Read it once with: terraform output -raw kion_client_secret"
  value       = local.kion_enabled ? azuread_application_password.kion[0].value : null
  sensitive   = true
}
