# IAM-10 (partial): email a team mailbox when someone activates Owner in PIM at the top management group.
# This sets one rule on the existing PIM policy for the Owner role: the activation alert to admins
# (Notification_Admin_EndUser_Assignment). PIM sends this email itself, so it does not depend on the
# Activity Log export, which misses management group events (see logging-design.md, LOG-07 build record).
# Default recipients stay on, so the existing admin emails continue.
#
# The policy already exists for every role at every scope. The role management policy API accepts PATCH
# only: azapi_update_resource sends PUT and fails with 400 "Not implemented exception" (tested 2026-12-05).
# azapi_resource_action sends the PATCH on apply and again whenever the body changes. It does not read the
# setting back, so a later portal change to the recipients is not shown by plan. Only the rule below is
# sent. Other rules in the policy (duration, MFA, approval) are left alone until the rest of IAM-10 is built.
# The Owner role definition ID is the built-in, tenant-independent GUID.

locals {
  owner_role_definition_guid = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"
}

resource "azapi_resource_action" "pim_owner_activation_notification" {
  count = try(local.config.pim_owner_notification.enabled, false) ? 1 : 0

  type        = "Microsoft.Authorization/roleManagementPolicies@2020-10-01"
  method      = "PATCH"
  resource_id = "${local.management_group_ids[local.config.pim_owner_notification.management_group]}/providers/Microsoft.Authorization/roleManagementPolicies/${local.owner_role_definition_guid}"

  body = {
    properties = {
      rules = [
        {
          id                         = "Notification_Admin_EndUser_Assignment"
          ruleType                   = "RoleManagementPolicyNotificationRule"
          notificationType           = "Email"
          notificationLevel          = "All"
          recipientType              = "Admin"
          isDefaultRecipientsEnabled = true
          notificationRecipients     = local.config.pim_owner_notification.additional_recipients
          target = {
            caller     = "EndUser"
            operations = ["All"]
            level      = "Assignment"
          }
        }
      ]
    }
  }
}
