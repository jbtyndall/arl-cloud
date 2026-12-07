locals {
  config = jsondecode(file(var.config_file))

  cloud               = try(local.config.cloud, "usgovernment")
  azurerm_environment = local.cloud == "usgovernment" ? "usgovernment" : "public"
  azuread_environment = local.cloud == "usgovernment" ? "usgovernmentl4" : "global"

  tenant_root_management_group_id = "/providers/Microsoft.Management/managementGroups/${local.config.tenant_id}"

  management_group_scope_paths = { for name in local.management_group_names : name => "/providers/Microsoft.Management/managementGroups/${name}" }

  top_management_group    = local.config.management_groups.top
  child_management_groups = toset(local.config.management_groups.children)
  management_group_names  = concat([local.top_management_group], tolist(local.config.management_groups.children))

  management_group_ids = merge(
    { (local.top_management_group) = azurerm_management_group.top.id },
    { for name, group in azurerm_management_group.child : name => group.id }
  )

  new_subscriptions      = try(local.config.subscriptions, {})
  existing_subscriptions = try(local.config.existing_subscriptions, {})

  subscription_ids = merge(
    { for name, sub in azurerm_subscription.this : name => sub.subscription_id },
    { for name, sub in local.existing_subscriptions : name => sub.subscription_id }
  )

  subscription_management_groups = merge(
    { for name, sub in local.new_subscriptions : name => sub.management_group },
    { for name, sub in local.existing_subscriptions : name => sub.management_group }
  )

  groups = try(local.config.groups, {})

  group_assignments = merge([
    for group_name, group in local.groups : {
      for assignment in try(group.assignments, []) :
      "${group_name}|${assignment.role}|${assignment.management_group}|${assignment.type}" => merge(assignment, { group = group_name })
    }
  ]...)

  eligible_assignments = { for key, a in local.group_assignments : key => a if a.type == "eligible" }
  active_assignments   = { for key, a in local.group_assignments : key => a if a.type == "active" }

  kion_enabled = try(local.config.kion.enabled, false)

  kion_platform_reader_enabled = local.kion_enabled && try(local.config.kion.platform_management_group, null) != null

  cost_export_enabled      = try(local.config.cost_export.enabled, false)
  cost_export_reader_group = try(local.config.cost_export.reader_group, null)

  activity_log_policy_enabled = try(local.config.activity_log_policy.enabled, false)

  nist_800_171_enabled = try(local.config.nist_800_171.enabled, false)

  activity_log_policy_role_definition_ids = [
    "/providers/microsoft.authorization/roleDefinitions/749f88d5-cbae-40b8-bcfc-e573ddc772fa",
    "/providers/microsoft.authorization/roleDefinitions/92aaf0da-9dab-42b6-94a3-d43ce8d16293",
  ]
}

resource "terraform_data" "validate_config" {
  lifecycle {
    precondition {
      condition     = alltrue([for name, mg in local.subscription_management_groups : contains(local.management_group_names, mg)])
      error_message = "A subscription in the config names a management group that is not in management_groups."
    }
    precondition {
      condition     = alltrue([for key, a in local.group_assignments : contains(local.management_group_names, a.management_group)])
      error_message = "A group assignment in the config names a management group that is not in management_groups."
    }
    precondition {
      condition     = alltrue([for key, a in local.group_assignments : contains(["eligible", "active"], a.type)])
      error_message = "Group assignment type must be \"eligible\" or \"active\"."
    }
    precondition {
      condition     = alltrue([for key, a in local.eligible_assignments : can(a.start) && can(a.end)])
      error_message = "Eligible assignments need \"start\" and \"end\" timestamps (RFC 3339, UTC). The tenant PIM policy caps eligibility at one year."
    }
    precondition {
      condition     = contains(local.management_group_names, try(local.config.tenant_settings.default_management_group, local.top_management_group))
      error_message = "tenant_settings.default_management_group is not in management_groups."
    }
    precondition {
      condition     = !local.kion_enabled || contains(local.management_group_names, local.config.kion.management_group)
      error_message = "kion.management_group is not in management_groups."
    }
    precondition {
      condition     = !local.kion_platform_reader_enabled || contains(local.management_group_names, local.config.kion.platform_management_group)
      error_message = "kion.platform_management_group is not in management_groups."
    }
    precondition {
      condition     = !local.cost_export_enabled || local.kion_enabled
      error_message = "cost_export grants the Kion service principal read access, so kion.enabled must be true."
    }
    precondition {
      condition     = !local.activity_log_policy_enabled || contains(local.management_group_names, local.config.activity_log_policy.management_group)
      error_message = "activity_log_policy.management_group is not in management_groups."
    }
    precondition {
      condition     = !local.nist_800_171_enabled || contains(local.management_group_names, local.config.nist_800_171.management_group)
      error_message = "nist_800_171.management_group is not in management_groups."
    }
  }
}
