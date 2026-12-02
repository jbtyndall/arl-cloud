resource "azapi_resource" "management_group_settings" {
  type      = "Microsoft.Management/managementGroups/settings@2021-04-01"
  name      = "default"
  parent_id = local.tenant_root_management_group_id

  schema_validation_enabled = false

  body = {
    properties = {
      defaultManagementGroup               = "/providers/Microsoft.Management/managementGroups/${try(local.config.tenant_settings.default_management_group, local.top_management_group)}"
      requireAuthorizationForGroupCreation = try(local.config.tenant_settings.require_authorization_for_group_creation, true)
    }
  }

  depends_on = [azurerm_management_group.top, azurerm_management_group.child]

  lifecycle {
    # The API accepts the full management group path but returns the bare name, so the body would differ on every plan.
    # Change these settings in the config, then taint this resource to re-apply them. Writing them needs elevated access at the tenant root.
    # schema_validation_enabled is a provider-side flag that an import leaves as true. Ignoring it avoids a no-op write that needs that same access.
    ignore_changes = [body, schema_validation_enabled]
  }
}
