resource "azurerm_management_group" "top" {
  name         = local.top_management_group
  display_name = local.top_management_group

  depends_on = [terraform_data.validate_config]
}

resource "azurerm_management_group" "child" {
  for_each = local.child_management_groups

  name                       = each.key
  display_name               = each.key
  parent_management_group_id = azurerm_management_group.top.id
}

resource "azurerm_management_group_subscription_association" "this" {
  for_each = local.subscription_management_groups

  management_group_id = local.management_group_ids[each.value]
  subscription_id     = "/subscriptions/${local.subscription_ids[each.key]}"
}
