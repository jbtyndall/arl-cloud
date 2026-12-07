# POL-02: NIST SP 800-171 Rev. 2 built-in initiative, assigned at mg-arlpsu in DoNotEnforce mode.
# DoNotEnforce reports compliance and changes nothing. That matters because four policies in the
# initiative default to modify or deployIfNotExists (the Guest Configuration extension and a
# system-assigned identity on VMs). With enforcement on, they would alter VMs in every subscription.
# The assignment still needs a managed identity (see below), but it holds no roles. This replaces the subscription-level assignment
# a58abae8c9d74be0822f451c on arl-hub-sub, which stays until this one reports compliance (LEG-01).

data "azurerm_policy_set_definition" "nist_800_171" {
  count = local.nist_800_171_enabled ? 1 : 0

  name = local.config.nist_800_171.initiative_id
}

resource "azurerm_management_group_policy_assignment" "nist_800_171" {
  count = local.nist_800_171_enabled ? 1 : 0

  name                 = local.config.nist_800_171.assignment_name
  display_name         = "NIST SP 800-171 Rev. 2 (audit)"
  description          = "Audits all subscriptions under mg-arlpsu against NIST SP 800-171 Rev. 2. Audit only. Does not block changes."
  management_group_id  = local.management_group_ids[local.config.nist_800_171.management_group]
  policy_definition_id = data.azurerm_policy_set_definition.nist_800_171[0].id
  enforce              = false
  location             = local.config.nist_800_171.location

  # Azure rejects any assignment of this initiative without a managed identity, even in DoNotEnforce
  # mode (ResourceIdentityRequired, proven 2026-12-07), because four of its policies deploy or modify.
  # The identity is granted no roles on purpose, so it cannot change anything.
  identity {
    type = "SystemAssigned"
  }

  # These two have no default in the initiative, so Azure requires a value. "na" matches the
  # assignment on arl-hub-sub. The deprecated logAnalyticsWorkspaceIDForVMAgents is left unset.
  parameters = jsonencode({
    membersToIncludeInLocalAdministratorsGroup = { value = "na" }
    membersToExcludeInLocalAdministratorsGroup = { value = "na" }
  })
}
