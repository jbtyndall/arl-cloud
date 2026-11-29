# ARL-Guardrails-Global: Close the `stacksets-exec-*` Bypass

Last updated: 2026-11-29

Status: **Applied at Root 2026-11-29** after the sandbox test passed. Live p-fk8c2yj2 matches the export `aws/govcloud/scps/ARL-Guardrails-Global.json`, and the retest at Root denied the bypass. The export `ARL-Guardrails-Global.json` was updated to match. The temporary test SCP and StackSet are deleted. The retest role `stacksets-exec-test` was deleted in ARL-ITS-Sandbox through `OrganizationAccountAccessRole` (the fix blocks the SSO admin), and a read-only check confirmed it is gone. Cybersecurity and ITS have been told. The `stacksets-exec-aab626…` role that remains in the sandbox is created by StackSets on each deploy, so leave it. The write log is in `centralized-ses-email-sending.md` Section 10.

## Test results (2026-11-29)

The proposed policy was attached to ARL-ITS-Sandbox as test SCP `ARL-Test-Guardrails-Fix` (p-m0hn0vpf), with Root unchanged.

| Check | Result |
|---|---|
| SSO admin creates `stacksets-exec-test` | Allowed (`iam:CreateRole` is not denied) |
| SSO admin attaches AdministratorAccess to it | **Denied**, explicit deny in p-m0hn0vpf. The bypass is closed |
| Service-managed StackSet to the sandbox (one SSM parameter) | Created and deployed, status `CURRENT` |
| Update the StackSet (v1 to v2) | Succeeded, parameter value confirmed `v2` |
| Delete instance and StackSet | Succeeded |
| Org sweep for other StackSet users | None found (see Risk) |

What CloudFormation did in the sandbox: it created `AWSServiceRoleForCloudFormationStackSetsOrgMember` and `stacksets-exec-aab626f64623152e815ce20edd8065c0` (AdministratorAccess, trusts the management account's StackSets service role). It did this while the fix was attached. The role creation is done by the AWS service, not an account principal, and that appears to be why the fix did not interfere. That is an inference from the result, not something I checked in the AWS docs.

The `stacksets-exec-aab626...` role was deleted afterward, before the Root rollout. The service-linked role `AWSServiceRoleForCloudFormationStackSetsOrgMember` stays. AWS creates it on first use and it is harmless.

Not tested: StackSets in an account whose `stacksets-exec-*` role already existed before the fix was attached, self-managed StackSets, and the Root-level rollout.

## Problem

`ARL-Guardrails-Global` (p-fk8c2yj2, attached at Root) exempts any role named `stacksets-exec-*` from its protections. The role name is not itself protected, and `iam:CreateRole` is not denied. Tested 2026-11-29 in ARL-ITS-Sandbox as the SSO AdministratorAccess user:

| Step | Result |
|---|---|
| Create `stacksets-exec-test` and attach AdministratorAccess | Allowed |
| Assume it and call `iam:PutRolePolicy` on an `ARL-*` role | Allowed |
| Same call as the SSO admin | Denied by p-fk8c2yj2 |

Any account administrator can get past every statement that exempts `stacksets-exec-*`: protected roles (including `ARL-SES-Sender-*` and its From lock), logging and GuardDuty protections, CloudWatch protections, and account defaults.

## Proposed change

One line in the `ProtectRoles` `Resource` list: `arn:*:iam::*:role/stacksets-exec-*`. The result is the export `aws/govcloud/scps/ARL-Guardrails-Global.json` (the old version is in git history, and `diff` between them shows only that line). The new size is 3766 bytes, under the 5,120 byte limit.

Why one line is enough: the other statements are bypassed by assuming a self-made `stacksets-exec-*` role with admin rights. Once `ProtectRoles` also covers that name, an account administrator cannot attach a policy to such a role, so the role is useless to them. The exempt principals (ARL-ITSCloudAdminRole, CT-GlobalAdmin, and so on) can still manage these roles.

## Risk

Not known yet: how CloudFormation StackSets create and use `stacksets-exec-*` roles in this organization.
- **Self-managed StackSets** use a `stacksets-exec-<admin account ID>` role that someone created in each target account. That role is exempt today. Under the fix, the CloudFormation service still assumes it, but nobody outside the exempt principals can change its policies. Whether anything needs to create or update it after the fix is unverified.
- **Service-managed StackSets** may not use a `stacksets-exec-*` role at all. Whether they create one in the target account is unverified. Step 4 of the test answers it.
- **Kion baselines (checked 2026-11-29, read-only).** In its-cloudtamer (301228987260) and ARL-ITS-Sandbox (882729674333), us-gov-west-1 and us-gov-east-1 (its-cloudtamer only), there are no StackSets, no `stacksets-exec-*` roles, and no `StackSet-*` stacks. The baselines (`ARL-Compliance-*`, `ARL-Default-Roles`, `cloudtamer-service-role`, and others) are ordinary stacks with no stack role set. Kion presumably deploys them through `cloudtamer-service-role` or `OrganizationAccountAccessRole`, which are exempt from `ProtectRoles`. Not confirmed: how Kion deploys (inferred).
- **Organization sweep (2026-11-29, read-only).** All 19 reachable accounts (including arlpsu-govcloud, ARL-ITS, and GIDS-Nimbus), both GovCloud regions: no StackSets, no `StackSet-*` stacks, and no role with `stackset` in its name. GIDS-Nimbus (30 plain stacks, no role trusting `cloudformation.amazonaws.com`) was spot-checked to confirm the scan sees real stacks. Not checked: ARL-CMS-J9-RAG (suspended, no access), commercial accounts, other regions, and CloudTrail history for StackSet use in the past.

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
3. Update the export in `aws/govcloud/scps/` (done), and delete the temporary `proposed/` folder (done).
4. Tell Cybersecurity and ITS. This was an existing gap, not an SES problem.

**Rollback.** The export in `aws/govcloud/scps/` now holds the fixed policy. The old policy is in git history (the commit before the fix). In Git Bash from the repo root, pick that commit with `git log --oneline -- aws/govcloud/scps/ARL-Guardrails-Global.json`, then:

```
git show <old-commit>:aws/govcloud/scps/ARL-Guardrails-Global.json > scratch-rollback.json
aws organizations update-policy --policy-id p-fk8c2yj2 --content file://scratch-rollback.json --profile arlpsu-govcloud --region us-gov-west-1
```

Run the lines one at a time and delete `scratch-rollback.json` afterward. The old policy is the current one minus the one `stacksets-exec-*` line.

## Open questions

- Who else in the organization relies on `stacksets-exec-*` roles? Check with `aws iam list-roles` in a few accounts and `aws cloudformation list-stack-sets` in arlpsu-govcloud and the Kion accounts.
- Does the exemption need to exist at all once service-managed StackSets are the standard?
- Should the SES StackSet use a dedicated, protected execution role instead?
