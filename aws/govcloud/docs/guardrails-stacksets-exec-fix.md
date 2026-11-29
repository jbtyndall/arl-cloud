# ARL-Guardrails-Global: Close the `stacksets-exec-*` Bypass

Last updated: 2026-11-29

Status: **Proposed. Nothing has been changed in AWS.** The only AWS writes so far are the throwaway test roles in ARL-ITS-Sandbox, which were deleted (design doc `centralized-ses-email-sending.md` Section 10).

## Problem

`ARL-Guardrails-Global` (p-fk8c2yj2, attached at Root) exempts any role named `stacksets-exec-*` from its protections. The role name is not itself protected, and `iam:CreateRole` is not denied. Tested 2026-11-29 in ARL-ITS-Sandbox as the SSO AdministratorAccess user:

| Step | Result |
|---|---|
| Create `stacksets-exec-test` and attach AdministratorAccess | Allowed |
| Assume it and call `iam:PutRolePolicy` on an `ARL-*` role | Allowed |
| Same call as the SSO admin | Denied by p-fk8c2yj2 |

Any account administrator can get past every statement that exempts `stacksets-exec-*`: protected roles (including `ARL-SES-Sender-*` and its From lock), logging and GuardDuty protections, CloudWatch protections, and account defaults.

## Proposed change

One line in the `ProtectRoles` `Resource` list: `arn:*:iam::*:role/stacksets-exec-*`. The file is `aws/govcloud/scps/proposed/ARL-Guardrails-Global.json`. Compare with the current export (`diff` shows only that line). The new size is 3766 bytes, under the 5,120 byte limit.

Why one line is enough: the other statements are bypassed by assuming a self-made `stacksets-exec-*` role with admin rights. Once `ProtectRoles` also covers that name, an account administrator cannot attach a policy to such a role, so the role is useless to them. The exempt principals (ARL-ITSCloudAdminRole, CT-GlobalAdmin, and so on) can still manage these roles.

## Risk

Not known yet: how CloudFormation StackSets create and use `stacksets-exec-*` roles in this organization.
- **Self-managed StackSets** use a `stacksets-exec-<admin account ID>` role that someone created in each target account. That role is exempt today. Under the fix, the CloudFormation service still assumes it, but nobody outside the exempt principals can change its policies. Whether anything needs to create or update it after the fix is unverified.
- **Service-managed StackSets** may not use a `stacksets-exec-*` role at all. Whether they create one in the target account is unverified. Step 4 of the test answers it.
- Whether the Kion baseline stacks use StackSets, and whether they touch `stacksets-exec-*` roles, has not been checked. Check before rollout (see Open questions).

## Test plan (ARL-ITS-Sandbox only, nothing at Root)

SCPs stack. An action must be allowed by every SCP in the path. Attaching a stricter test copy to the sandbox tests the new rule without touching Root.

1. **Back up.** The rollback copy is `aws/govcloud/scps/ARL-Guardrails-Global.json`. It matched the live policy on 2026-11-29 and is committed.
2. **Create** test SCP `ARL-Test-Guardrails-Fix` from the proposed JSON and **attach** it to ARL-ITS-Sandbox (882729674333). Two Organizations writes.
3. **Re-run the bypass test.** Create `stacksets-exec-test`, attach AdministratorAccess. Expected: the attach is now **denied**.
4. **StackSet test.** From arlpsu-govcloud, create a small service-managed StackSet (one harmless resource, for example an SSM parameter) targeting only the sandbox account in us-gov-west-1. Expected: it deploys. Then update it, then delete the instance and the StackSet. Note whether a `stacksets-exec-*` role appeared in the sandbox.
5. **Clean up.** Detach and delete the test SCP, and delete any leftover test roles.

If step 4 fails, stop. The error text says which principal and action to exempt or protect differently.

## Rollout

After the sandbox test passes:

1. Update p-fk8c2yj2 at Root with the proposed JSON (`aws organizations update-policy`). One write that affects every account.
2. Re-run the bypass test in the sandbox and confirm a baseline stack still updates cleanly.
3. Re-export the policy into `aws/govcloud/scps/`, move the proposed file's contents there, and delete `proposed/`.
4. Tell Cybersecurity and ITS. This was an existing gap, not an SES problem.

**Rollback:** `aws organizations update-policy --policy-id p-fk8c2yj2 --content file://aws/govcloud/scps/ARL-Guardrails-Global.json --profile arlpsu-govcloud --region us-gov-west-1` from the repo root, using the committed export.

## Open questions

- Who else in the organization relies on `stacksets-exec-*` roles? Check with `aws iam list-roles` in a few accounts and `aws cloudformation list-stack-sets` in arlpsu-govcloud and the Kion accounts.
- Does the exemption need to exist at all once service-managed StackSets are the standard?
- Should the SES StackSet use a dedicated, protected execution role instead?
