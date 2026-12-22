# Protected IAM Roles and How to Deploy Them

Last updated: 2026-12-08

Why a normal SSO deploy cannot create or change roles named `ARL-*`, which principals can, and how to deploy anyway. Written after this came up repeatedly during the SES and firewall monitoring work. Read this before planning any stack that creates an `ARL-*`, `CT-*`, or `stacksets-exec-*` role in a GovCloud account.

## The block

The `ProtectRoles` statement in the SCP `ARL-Guardrails-Global` (p-fk8c2yj2, attached at Root, export in `aws/govcloud/scps/ARL-Guardrails-Global.json`) denies these actions on the roles listed below:

`iam:AttachRolePolicy`, `DeleteRole`, `DeleteRolePermissionsBoundary`, `DeleteRolePolicy`, `DetachRolePolicy`, `PutRolePermissionsBoundary`, `PutRolePolicy`, `UpdateAssumeRolePolicy`, `UpdateRole`, `UpdateRoleDescription`.

Protected role names: `ARL-*`, `CT-*`, `arl-compliance/*`, `stacksets-exec-*`, `Okta-Idp-cross-account-role`, `cloudtamer-service-role`, `OrganizationAccountAccessRole`.

`CreateRole` is not on the list. An SSO admin can create an `ARL-*` role but cannot attach a policy to it, edit it, or delete it. That leaves an orphan only an exempt principal can clean up. Do not do that.

## Who is exempt

| Principal | Where it exists | How a person reaches it |
| --- | --- | --- |
| `CT-GlobalAdmin` | Every account under OU `00 ARL`, with `AdministratorAccess` | A Kion STAK for the GlobalAdmin cloud access role. Kion groups `AWS-Global-CloudAdmins` and `cloudtamer-Admins`. See `kion/docs/kion-access-roles.md` |
| `ARL-ITSCloudAdminRole` | `ARL-ITS` (checked 2026-12-08). Not in `ARL-ITS-Sandbox` | Okta SAML. Not checked whether John's Okta groups map to it |
| `OrganizationAccountAccessRole` | Not checked in `ARL-ITS`. Worked in `ARL-ITS-Sandbox` on 2026-11-23 | From the management account. Broad, so not for routine deploys |
| `cloudtamer-service-role`, `arl-compliance/*` | Service roles | Not for people |
| `stacksets-exec-*` | Created by StackSets in member accounts | A service-managed StackSet creates the role, so it works for StackSet deploys. It was a bypass until fixed at Root on 2026-11-29. See `guardrails-stacksets-exec-fix.md`. Do not create roles with this name by hand |

The SSO role `AWSReservedSSO_AdministratorAccess_*` is **not** exempt. This is the profile `arl-its-govcloud` uses.

## Correction: CT-GlobalAdmin is usable by hand

An earlier version of the SES doc said `CT-GlobalAdmin` is "not usable by hand" because its trust policy names only Kion's instance role. That is wrong in practice. Kion assumes the role and issues short-term access keys (STAKs) to a person in the right group. John can get STAKs for it. The trust policy only means a person cannot assume it with an SSO login.

## How to deploy a stack that creates an ARL-* role

1. In Kion, pull a STAK for the GlobalAdmin cloud access role in the target account.
2. Put the keys in a shell or a named profile. Do not paste them into chat, a file, or a log, and do not change `~/.aws/config` without saying so.
3. Confirm the identity before deploying:

```
aws sts get-caller-identity --profile <profile>
```

The ARN should show `CT-GlobalAdmin` and the target account ID.

4. Run `cloudformation package` and `deploy` with that profile.
5. Use the normal SSO profile for everything else. `CT-GlobalAdmin` is `AdministratorAccess`.

Tested 2026-12-08 in `ARL-ITS` with the profile `arl-its-ctglobaladmin` (`sts get-caller-identity` showed `CT-GlobalAdmin`, account 890884507059): a CloudFormation stack created `ARL-SES-Sender-Test` with an inline policy, updated the policy (`test-v1` to `test-v2`), and was deleted. `get-role` then returned `NoSuchEntity` and the stack was gone. The throwaway stack and role are cleaned up. The same stack was not tried as the SSO admin, so the failure case in the SCP section above comes from the 2026-11-23 evidence, not from this test.

## The SES sender SCP and the monitoring roles

`scp-deny-ses-send-except-approved.json` denies SES send actions unless the calling role matches `ARL-SES-Sender-*`. It is attached to `ARL-ITS-Sandbox` only. `ARL-ITS` has only `FullAWSAccess`, so the firewall monitoring roles sent mail without matching the pattern. They were named `its-firewall-monitor-notifier-role` and `its-firewall-monitor-remediator-role`, and were renamed on 2026-12-08 (see below) so they keep working if the SES SCP goes to Root.

The SCP checks the **execution role of the Lambda**, so the role must match the pattern. It cannot be a separate sender role. The notifier role only writes logs and sends mail. The remediator role also has EC2 and SSM permissions.

Done 2026-12-08: one role per function, `ARL-SES-Sender-FirewallNotifier` and `ARL-SES-Sender-FirewallRemediator`, deployed as `CT-GlobalAdmin` with the profile `arl-its-ctglobaladmin`. The stack `arl-monitoring-firewall` replaced both roles (it was `UPDATE_COMPLETE`, and the SSM auto-restart mode stayed `enabled`). The notifier sent real `[ALARM]` and `[OK]` emails from `alerts@aws.arl.psu.edu` through the new role right afterward. The remediator's new role and email were **not** exercised, because that needs a real restart of a firewall. Only unit tests cover its email.

Every later deploy of that stack that touches those two roles needs the STAK. Deploys that change only Lambda code or alarm text were not retested with the SSO profile after the rename.

## Plan and status

| Step | Status |
| --- | --- |
| Confirm John can pull a STAK for `ARL-ITS` | Done 2026-12-08. Profile `arl-its-ctglobaladmin` resolves to `CT-GlobalAdmin` |
| Test stack as `CT-GlobalAdmin`: create, update, and delete `ARL-SES-Sender-Test` | Done 2026-12-08. Passed, cleaned up, verified gone |
| Decision: one role per function (`ARL-SES-Sender-FirewallNotifier`, `ARL-SES-Sender-FirewallRemediator`) | Decided by John 2026-12-08 |
| Rename the two monitoring roles in `firewall-monitoring.yaml` and show the change set before executing | Done 2026-12-08. Executed as `CT-GlobalAdmin`, `UPDATE_COMPLETE` |
| Record the result here and in `centralized-ses-email-sending.md` Section 4 | Done here. Section 4 still says the StackSet path is untested, which is true |
| Test the remediator's new role and email with a real restart | Not done. Needs a restart of a firewall, so it waits for a real event or a planned one |
| Test deploying Lambda-code-only changes with the SSO profile after the rename | Not done |
