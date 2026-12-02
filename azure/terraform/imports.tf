locals {
  import_existing = try(local.config.import_existing, false)

  import_subscription_ids = merge(
    { for name, sub in local.new_subscriptions : name => sub.subscription_id if can(sub.subscription_id) },
    { for name, sub in local.existing_subscriptions : name => sub.subscription_id }
  )

  import_child_groups  = local.import_existing ? { for name in local.child_management_groups : name => name } : {}
  import_top_group     = local.import_existing ? { (local.top_management_group) = local.top_management_group } : {}
  import_subscriptions = { for name, sub in local.new_subscriptions : name => sub.subscription_id if local.import_existing && can(sub.subscription_id) }
  import_placements    = local.import_existing ? local.import_subscription_ids : {}
  import_groups        = local.import_existing ? { for name, group in local.groups : name => group if can(group.object_id) } : {}
  import_eligible      = local.import_existing ? { for key, a in local.eligible_assignments : key => a if can(local.groups[a.group].object_id) } : {}
  import_settings      = local.import_existing ? { settings = "default" } : {}
}

import {
  for_each = local.import_top_group
  to       = azurerm_management_group.top
  id       = "/providers/Microsoft.Management/managementGroups/${each.value}"
}

import {
  for_each = local.import_child_groups
  to       = azurerm_management_group.child[each.key]
  id       = "/providers/Microsoft.Management/managementGroups/${each.value}"
}

import {
  for_each = local.import_subscriptions
  to       = azurerm_subscription.this[each.key]
  id       = "/providers/Microsoft.Subscription/aliases/${each.key}"
}

import {
  for_each = local.import_placements
  to       = azurerm_management_group_subscription_association.this[each.key]
  id       = "/providers/Microsoft.Management/managementGroups/${local.subscription_management_groups[each.key]}/subscriptions/${each.value}"
}

import {
  for_each = local.import_groups
  to       = azuread_group.this[each.key]
  id       = "/groups/${each.value.object_id}"
}

import {
  for_each = local.import_eligible
  to       = azurerm_pim_eligible_role_assignment.this[each.key]
  id       = "${local.management_group_scope_paths[each.value.management_group]}|${data.azurerm_role_definition.assigned[each.key].id}|${local.groups[each.value.group].object_id}"
}

import {
  for_each = local.import_settings
  to       = azapi_resource.management_group_settings
  id       = "${local.tenant_root_management_group_id}/settings/${each.value}?api-version=2021-04-01"
}
