resource "azuread_group" "this" {
  for_each = local.groups

  display_name            = each.key
  description             = each.value.description
  security_enabled        = true
  mail_enabled            = false
  assignable_to_role      = try(each.value.role_assignable, false)
  prevent_duplicate_names = true
  owners                  = try(each.value.owners, [])
  members                 = try(each.value.members, [])

  lifecycle {
    ignore_changes = [owners, members]
  }
}
