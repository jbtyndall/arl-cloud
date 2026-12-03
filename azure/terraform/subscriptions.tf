resource "azurerm_subscription" "this" {
  for_each = local.new_subscriptions

  subscription_name = each.key
  alias             = try(each.value.alias, each.key)
  billing_scope_id  = local.config.billing.enrollment_account_scope
  workload          = try(each.value.workload, null)
  tags              = try(each.value.tags, null)

  depends_on = [terraform_data.validate_config]

  lifecycle {
    prevent_destroy = true
    # The provider does not return billing_scope_id or workload on read, so an imported subscription would otherwise be replaced
    ignore_changes = [billing_scope_id, workload]
  }
}
