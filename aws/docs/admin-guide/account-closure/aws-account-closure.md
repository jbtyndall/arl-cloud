# AWS Account Closure

Last updated: 2026-12-07

When a project with an associated AWS account is completed, if there is to be no further sustaining activity supported by overhead funds, the project account should be closed. GovCloud accounts are closed by closing their underlying commercial account.

For the ordered run sheet, use [aws-account-closure-checklist.md](aws-account-closure-checklist.md). This document holds the reasoning and the closure log.

References:

- Closing an AWS GovCloud Account: https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/Closing-govcloud-account.html
- Close Your AWS Account: https://aws.amazon.com/premiumsupport/knowledge-center/close-aws-account/

## Preparation

All assets, particularly any cost-carrying services, must be deleted from the GovCloud account. When the commercial account is closed, it goes into a 90-day suspended state during which it can be re-opened if needed. During this 90-day hold, the GovCloud account is still active and accessible and will continue to generate charges if there are any active services. Besides services that were actively used in the duration of the project, supporting infrastructure such as the Transit Gateway attachment, the project VPC, any local AMIs stored in the account, S3 buckets, etc. must be cleaned up. Examine the spend reports of the account in Kion to identify all objects generating charges.  If the AWS Support Plan was upgraded, also remember to downgrade to the Basic Support Plan (from the Commercial account).

If any assets are to be preserved, they can be downloaded, copied to another account, or exported (for example EC2 instances or AMIs using the VM import/export process).

An "Archive" OU in Kion exists to facilitate the close-out process.

### Required role for cleanup

The `ARL-Guardrails-Global` SCP (GovCloud and commercial) blocks several actions that closure needs. The standard `AdministratorAccess` SSO role is not exempt. Use `CT-GlobalAdmin` (Kion short-term keys) or `ARL-ITSCloudAdminRole` for any step that hits an explicit deny. Exempt principals are `ARL-ITSCloudAdminRole`, `CT-GlobalAdmin`, `arl-compliance/*`, `cloudtamer-service-role`, and `stacksets-exec-*`. The blocked actions include:

- `ec2:DeleteFlowLogs`, which makes deleting a project VPC stack fail partway through
- `logs:DeleteLogGroup` on `/arl/*`, `ARL-Base-*`, and `/aws/lambda/ARL-Compliance-*`
- `guardduty:StopMonitoringMembers`
- `config:DeleteConfigRule` and related Config actions

The root user is also not exempt from the logging and log group denies. It is exempt from the account-settings deny, so closing the account as root works.

The account closure process should not be started until the month AFTER the project resources have been deleted, so that usage during the final month is still charged to the project's normal funding source.

## Process

1. Ensure the project users have no further need to access the account and that all account resources were cleaned up in the prior billing period.
2. Delete the account-specific inputs (Description/Metadata) from the Splunk Add-On for AWS configuration in the Splunk Heavy Forwarder AWS instance(s).
3. Remove all non-inherited Cloud Access roles from the project. If they are not used elsewhere, delete the associated groups:
   - Delete the SAML group mapping in Kion from Users → Identity Management Systems → Okta → User Group Associations
   - Delete the Kion group(s) from Users → User Groups
   - Delete the AD group(s)
4. Move the entire project to the Archive OU in Kion.
   - Choose to "Remove all inherited Cloud Rules" This will cleanly break down the Cloud Rules and associated CloudFormation templates, and cloud access roles which do not need to be preserved on an account undergoing closure, and will restrict access to just global admins. If the account being closed was one of several on a project and not all are being closed, then create a new project under the Archived OU and only move the closing project there.
   - Choose to "Preserve financial history on the current OU" - this will archive the project in its current OU to preserve its history, and will create a new one in the Archive OU.
   - Create a spend plan to cover the current month +3 (so a 4-month period), with a small amount (ex: $10) to cover any residual monitoring charges during the closure period.
5. Complete the removal of any remaining resources not directly tied to the remaining compliance rules of the Archive OU.
   - CloudFormation stacks in all US regions, except for the cloudformation-service-role stack (the cloudtamer-service-role stack in GovCloud)
   - Terminate EC2 instances first. Manually created security groups (for example `launch-wizard-*`) are not part of the VPC stack and block its deletion, so delete them before deleting the stack.
   - Empty and delete all S3 buckets. Buckets with versioning must have every object version and delete marker removed. `delete-objects` accepts at most 1,000 keys per call, so delete in batches of 500 and repeat until the bucket is empty. A single listing page can contain only delete markers, so do not stop at the first page with no versions.
   - Delete all CloudWatch Log Groups in all US regions (requires `CT-GlobalAdmin` for the protected prefixes above)
   - A tool like aws-nuke or cloud-nuke can help clean up the remaining resources, but for a typical project account a handful of explicit deletes is more predictable
6. Suspend GuardDuty for the account being closed. GuardDuty is administered from the ITS Shared Services accounts, so this must run there as `CT-GlobalAdmin` or `ARL-ITSCloudAdminRole`. Open GuardDuty, go to Accounts, select the account being closed, and Suspend. Repeat for every US region on each side:
   - GovCloud: ARL-ITS (890884507059), regions us-gov-west-1 and us-gov-east-1, for the GovCloud account
   - Commercial: ARL-ITS (808000717462), regions us-east-1, us-east-2, us-west-1, and us-west-2, for the commercial account
   - CLI equivalent per region: `aws guardduty stop-monitoring-members --detector-id <id> --account-ids <account-id>`. A suspended member shows as `Disabled`.
   - The Firewall Manager admin account is also 890884507059 (see the next step).
   - Practical notes from the J9-RAG closure:
     - The standard `AdministratorAccess` SSO role is denied by the SCP, so use `CT-GlobalAdmin` Kion short-term keys for the ITS account, or sign in to the console as `ARL-ITSCloudAdminRole`.
     - Commercial ITS (808000717462) had no CLI profile set up. Either add a stub profile for the Kion keys or use the console.
     - Commercial ITS has no `CT-GlobalAdmin` role. Use the console as `cloudtamer-service-role` or `ARL-ITSCloudAdminRole`, in a separate browser window that is not signed in through IAM Identity Center. Otherwise the console keeps the `AdministratorAccess` session and the SCP denies the suspend (OEX closure, 2026-12-07).
     - If the terminal cannot open a browser, use `aws sso login --profile <name> --no-browser`.
     - Suspend in every region listed above. A missed region leaves that detector active.
6a. Remove the GovCloud account from Firewall Manager policy scope. The `SecurityGroup-Audit` policy applies to every account in the organization and deploys an `FMManagedSGContentAuditConfigRule...` Config rule into each member account. Add the account to the policy's exclude list from the Firewall Manager admin account (890884507059). The rule cannot be deleted from inside the member account. After the exclusion, Firewall Manager removed the rule on its own (verified for 699132915126 in us-gov-west-1). If it lingers, it is idle without a Config recorder and does not need to block closure. The OEX closure (2026-12-07) found no console path for the exclusion in GovCloud, so it used `aws fms put-policy`. That call fails when the list holds a closed (suspended) account, so drop closed accounts in the same edit. Details are in the checklist, step 3.8.
7. Log into the commercial account AWS Console using the root user (primary account email) by performing a password reset on the account.
   - Delete any remaining CloudFormation stacks in all US regions, except for the cloudformation-service-role stack
   - Empty and delete all S3 buckets, if any
   - Delete all CloudWatch Log Groups in all US regions. Groups matching `ARL-Base-*`, `/arl/*`, or `ARL-Compliance-*` cannot be deleted by the root user. Use `CT-GlobalAdmin` or `ARL-ITSCloudAdminRole`.
   - If the account had a paid support plan, cancel it (revert to Developer support)
8. Click the account menu in the top-right and choose My Account.
9. Scroll to the Close Account section at the bottom of the page. Review and acknowledge all of the checkboxes, then click Close Account.

  ![](images/aws-account-closure-01.png)

After the post-closure period has lapsed and the account is completely closed (should show as "Inaccessible" in Kion), do the following:

1. Delete the account from Kion and archive the project.
2. In the commercial partition, StackSet instances for the closed account will now show up as invalid and interfere with future StackSet operations. Run the following AWSCLI commands against the ITS Shared Services commercial account to delete the CloudFormation StackSet instances from the closed account. Replace "123456789012" with the 12-digit commercial account number of the closed account. Kion shows the linked commercial account ID on the GovCloud account's detail page. Run the commands for every region the StackSets are deployed in, not only us-east-2. Note if you run the following from the ARLPSU org root account, omit the "--call-as DELEGATED_ADMIN" option.

```
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Default-Roles --accounts 123456789012 --regions us-east-2 --retain-stacks
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Compliance-CloudTrail --accounts 123456789012 --regions us-east-2 --retain-stacks
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Compliance-DeleteDefaultVPCs --accounts 123456789012 --regions us-east-2 --retain-stacks
```

## AWS CLI notes for cleanup

- Always pass `--profile`. Commercial and GovCloud SSO logins are separate sessions.
- On the commercial profiles, plain `aws sts get-caller-identity` failed with `InvalidClientTokenId`. Adding `--endpoint-url https://sts.us-east-1.amazonaws.com` worked.
- Commercial S3 calls need `--region us-east-1`. Without it, `list-buckets` returned `InvalidToken`.
- A profile name in `~/.aws/credentials` that matches an SSO profile in `~/.aws/config` takes precedence over SSO. Stale static keys there will break SSO logins. Remove short-term Kion key profiles from `credentials` when the closure is done.
- In Git Bash, pass JSON to `delete-objects` as `file://` with a path from `cygpath -m`. Inline JSON hit "Argument list too long".

## Standard reply to the requester

Post this on the ticket when the closure is initiated. Fill in the placeholders. Keep it plain: no commands, no checklist IDs.

- `<Requester name>`: the person on the ticket.
- `<account name>` and `<GovCloud account ID>`: from Kion.
- `<hold end month>`: the month the 90-day hold ends. Count 90 days from the day the account was closed, not from the ticket date.
- `<billing month>`: the month in which resources were still running before they were deleted. AWS bills in arrears, so its final charge arrives at the start of the next month.
- `<hold start date>`: the day the account was closed. Charges during the hold start here.

```
Hey <Requester name>, per your request, we have initiated the account closure process for <account name> (<GovCloud account ID>). Because this is a GovCloud account, AWS holds it in a suspended state for 90 days before it fully closes. We'll close out this ticket once AWS sends final confirmation of the account closure in <hold end month>.

All resources have been deleted. AWS bills in arrears, so a final charge for <billing month> will arrive at the beginning of the following month, since resources were still running for part of that month.

There may be minimal charges from <hold start date> onward while the account is in its 90-day hold; however, ITS typically covers these as part of operational overhead, so nothing will be needed from you during that period.

If you need to use AWS in the future, please submit a new AWS Account Request.
```

The wording is John's. Two things differ between closures, so check them each time:

- The hold end month is not always the same. J9-RAG closed 2026-11-28 and its hold ends 2027-02-26. OEX closed 2026-12-07 and its hold ends 2027-03-07.
- If the resources were deleted in the same month the account was closed, the billing month and the hold start date fall in the same month. Say so in the reply, because the requester may otherwise expect no further charges after the final bill.

## Closure log

| Project | GovCloud account | Commercial account | Initiated | Expected final | Status |
|--- | --- | --- | --- | --- | ---|
| ARL-CMS-J9-RAG (Kion project 54) | 699132915126 | 858977493204 | 2026-11-28 | 2027-02-26 | Closure initiated. In 90-day hold. Remaining: delete in Kion and archive the project, then delete the StackSet instances. |

| ARL-MMSO-OEX-Communications (Kion project 55, originally 44) | 554608397257 | 759210287087 | 2026-12-07 | 2027-03-07 | Closure initiated. Commercial account shows SUSPENDED. In 90-day hold. Remaining: delete in Kion and archive the project, then delete the StackSet instances. |

Kept in place during cleanup because they are managed centrally: the `cloudtamer-service-role` stacks, the StackSet-owned stacks (`ARL-Compliance-CloudTrail`, `ARL-Default-Roles`, `ARL-Compliance-DeleteDefaultVPCs`), and the `arl-compliance-BaselineCloudTrail` trail. Funding: no Kion spend plan was created. The funding source expired in July 2026, and ITS covers charges from 12/1 onward. A final November charge is still being resolved.
