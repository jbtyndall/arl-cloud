data "azurerm_role_definition" "assigned" {
  for_each = local.group_assignments

  name  = each.value.role
  scope = local.management_group_ids[each.value.management_group]
}

resource "azurerm_pim_eligible_role_assignment" "this" {
  for_each = local.eligible_assignments

  scope              = local.management_group_ids[each.value.management_group]
  role_definition_id = data.azurerm_role_definition.assigned[each.key].id
  principal_id       = azuread_group.this[each.value.group].object_id
  justification      = try(each.value.justification, "Managed by Terraform")

  schedule {
    start_date_time = each.value.start
    expiration {
      end_date_time = each.value.end
    }
  }

  lifecycle {
    # The live assignment was made in the portal with a different justification and a start time the API rewrites.
    # Either one would force a replacement, which would delete the working Owner eligibility.
    ignore_changes = [justification, schedule[0].start_date_time]
  }
}

resource "azurerm_role_assignment" "active" {
  for_each = local.active_assignments

  scope                = local.management_group_ids[each.value.management_group]
  role_definition_name = each.value.role
  principal_id         = azuread_group.this[each.value.group].object_id
  principal_type       = "Group"
}
