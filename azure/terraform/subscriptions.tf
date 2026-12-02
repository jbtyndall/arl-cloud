resource "azurerm_subscription" "this" {
  for_each = local.new_subscriptions

  subscription_name = each.key
  alias             = each.key
  billing_scope_id  = local.config.billing.enrollment_account_scope
  workload          = try(each.value.workload, "Production")
  tags              = try(each.value.tags, {})

  depends_on = [terraform_data.validate_config]

  lifecycle {
    prevent_destroy = true
  }
}
