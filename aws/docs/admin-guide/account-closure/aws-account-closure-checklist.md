# AWS Account Closure Checklist

Last updated: 2026-12-19

Ordered checklist for closing a project account. Work top to bottom and do not skip ahead. This is the run sheet. The reasoning, references, and the closure log are in [aws-account-closure.md](aws-account-closure.md).

Each step names who does it:

- **Claude**: read-only checks and deletes the standard SSO role is allowed to make.
- **John (elevated)**: deletes the `ARL-Guardrails-Global` SCP blocks for `AdministratorAccess`. They need `CT-GlobalAdmin` Kion short-term keys or `ARL-ITSCloudAdminRole`. Claude gives the exact commands. The auto-mode classifier has blocked Claude's destructive calls with the elevated profile, so John runs them with `! `.
- **John (manual)**: console and Kion steps that have no CLI path (Splunk, Kion, root login).

Replace `<profile>` with the account's SSO profile (for example `mmso-oex-communications-govcloud`), `<elevated>` with the temporary Kion-key profile, and `<govcloud-id>` and `<commercial-id>` with the 12-digit IDs.

## Rules that apply to every step

- Always pass `--profile` and `--region`. Do both GovCloud regions (`us-gov-west-1` and `us-gov-east-1`) for every regional check.
- Name the elevated profile `<project>-ctglobaladmin-govcloud` in `~/.aws/credentials`. Never reuse a name that matches an SSO profile in `~/.aws/config`, because the static keys win and break the SSO login. Remove the profile in step 3.12.
- Git Bash rewrites a leading `/` in arguments. Prefix any command with a `/` argument (log group names) with `MSYS_NO_PATHCONV=1`.
- Delete by explicit name, one resource per command. Do not loop over a pattern with the elevated profile.
- Before deleting anything, find out what owns it. Anything created by a StackSet stack (`ARL-Compliance-*`, `ARL-Default-Roles`) or `cloudtamer-service-role` stays until the Archive OU move (step 3.4) removes it. That includes the `arl-local-*` log buckets (owned by `ARL-Compliance-LogBuckets`), the `/arl/cloudtrail` log group, and the `/aws/lambda/ARL-Compliance-*` log groups.
- Log every deletion in the ticket record as you go.

## Scripts

- `scripts/aws/Get-ProjectAwsInventory.ps1` does steps 0.4 and 0.5 and the re-inventories (1.9, 3.5). It is read-only.
- `scripts/aws/Remove-ProjectAwsResources.ps1` does steps 1.3 to 1.8 and 3.6. Run it with `-WhatIf` first. It prints the plan, asks you to type the account ID, and deletes only Project resources that no stack owns. It lists anything it cannot delete as MANUAL. Pass `-ElevatedProfile` for the VPC stack, flow log group, and other items the SCP blocks. Run both with `! ` and expect about 2 minutes per scan.
- `scripts/kion/Get-KionClosureState.ps1` is read-only and does step 0.2 and the planning for 3.3 and 3.4. `scripts/kion/Close-KionProject.ps1` does 3.3 and 3.4: it deletes the cloud access roles and the project's own user groups, then moves the project to Archive. Run it with `-WhatIf` first. It does not touch Entra, Okta, or AD, so remove the Entra group by hand (the report lists the name). The move archives the old project under a new name and creates a new project in Archive, so the account's Kion ID changes. Kion then removes the compliance stacks over several minutes.
- Live deletes in the remove script are untested as of 2026-12-07. The only live run was OEX with an empty plan. Watch the first real closure and fix what breaks.
- The scripts match central resources by name (`ARL-*`, `cloudtamer-*`, `kion-*`). Read the plan before you confirm it.

## Phase 0: Confirm and inventory (read-only)

- [ ] 0.1 **John**: Confirm the requester approved the closure, and what they want preserved. Record the approval in the ticket.
- [ ] 0.2 **John**: Get the account details from Kion: project ID, GovCloud account ID, linked commercial account ID (on the GovCloud account's detail page), and the funding source or charge number. A number on the ticket may be a charge number, not an account ID.
- [ ] 0.3 **Claude**: Confirm the identity of the account.

```
aws sts get-caller-identity --profile <profile>
```

```
aws organizations describe-account --account-id <govcloud-id> --profile arlpsu-govcloud --query "Account.[Name,Email,Status,JoinedMethod]" --output text
```

- [ ] 0.4 **Claude**: Inventory both regions. Check EC2 instances, volumes, snapshots, AMIs, Elastic IPs, NAT gateways, VPCs, TGW attachments, VPC endpoints, non-default security groups, CloudFormation stacks, RDS instances and clusters, Lambda, load balancers, log groups, ECR, DynamoDB, SES identities, Secrets Manager, customer KMS keys, SNS, S3 buckets (with object version counts), IAM users, Route 53 zones, WorkSpaces, and Backup vaults.
- [ ] 0.5 **Claude**: For each stack, bucket, and log group found, list what owns it (`aws cloudformation list-stack-resources`). Sort the inventory into two lists: project resources to delete in Phase 1, and compliance resources that stay until step 3.4.
- [ ] 0.6 **Claude**: Record the inventory in the ticket.

## Phase 1: Delete project resources (do this in the current billing month)

- [ ] 1.1 **John (manual)**: Get `CT-GlobalAdmin` short-term keys from Kion (project, Cloud Access, the account, short-term access keys). Add them to `~/.aws/credentials` under `<project>-ctglobaladmin-govcloud`. Keys expire quickly, so do this right before the elevated steps.
- [ ] 1.2 **Claude**: Check the elevated profile.

```
aws sts get-caller-identity --profile <elevated>
```

- [ ] 1.3 **Claude**: Terminate EC2 instances. Check termination protection and each volume's `DeleteOnTermination` first. Then delete any volumes, snapshots, AMIs, Elastic IPs, NAT gateways, VPC endpoints, load balancers, and databases that remain.
- [ ] 1.4 **Claude**: Delete manually created security groups (`launch-wizard-*`). They are not part of the VPC stack and block its deletion. Confirm no network interface uses them first.
- [ ] 1.5 **John (elevated)** or **Claude** if allowed: Delete the project VPC stack (`<project>-vpc`). It fails partway without the elevated role because of `ec2:DeleteFlowLogs`.

```
aws cloudformation delete-stack --stack-name <project>-vpc --profile <elevated> --region us-gov-west-1
```

- [ ] 1.6 **Claude**: Verify the VPC is gone and the TGW attachment shows `deleted`.
- [ ] 1.7 **John (elevated)**: Delete the VPC flow log group, which the stack leaves behind.

```
MSYS_NO_PATHCONV=1 aws logs delete-log-group --log-group-name /arl/vpcflow/<vpc-id> --profile <elevated> --region us-gov-west-1
```

- [ ] 1.8 **Claude**: Empty and delete S3 buckets that are not owned by a compliance stack (for example `cf-templates-*`). Delete every object version and delete marker, in batches of 500 or fewer, until the bucket is empty. A listing page can hold only delete markers, so do not stop at the first empty page.
- [ ] 1.9 **Claude**: Re-run the inventory (0.4). Only the compliance list from 0.5 should remain.
- [ ] 1.10 **Claude**: Release the project's VPC range in `aws/govcloud/docs/networking/aws-ip-allocations.md`.
- [ ] 1.11 **Claude**: Record in the ticket the date the resources were deleted. Phase 3 cannot start before the first day of the next month.
- [ ] 1.12 **John**: Add an Outlook reminder for the first day of the next month to start Phase 3.

## Phase 2: Wait

- [ ] 2.1 Wait until the month after Phase 1. Usage in the final month stays with the project's normal funding source.

## Phase 3: Close the account

- [ ] 3.1 **John**: Confirm again that no project user needs the account.
- [ ] 3.2 **John (manual)**: Delete the account's inputs (Description/Metadata) from the Splunk Add-On for AWS configuration on the Splunk Heavy Forwarder AWS instances.
- [ ] 3.3 **John (manual)**: In Kion, remove all non-inherited Cloud Access roles from the project. If the groups are not used elsewhere, delete the SAML group mapping (Users, Identity Management Systems, ARL Single Sign-On, User Group Associations. The groups belong to ARL Single Sign-On, not the ARL WebAuth (Okta) entry), the Kion group (Users, User Groups), and the AD group.
- [ ] 3.4 **John (manual)**: In Kion, move the project to the Archive OU. Choose "Remove all inherited Cloud Rules" and "Preserve financial history on the current OU". If the project has several accounts and only one is closing, create a new project under the Archive OU and move only that one. Create a spend plan covering the current month plus 3 (four months) for about $10.
- [ ] 3.5 **Claude**: Re-run the inventory. Compare it to the compliance list from 0.5 to see what the Archive move removed.
- [ ] 3.6 **Claude** and **John (elevated)**: Delete what is left and is not part of the permanent set. Claude deletes what the SSO role is allowed to. Claude gives John the exact named commands for the rest.
  - Leave `cloudtamer-service-role` (the `cloudtamer-service-role` stack in GovCloud).
  - The J9-RAG closure also left the StackSet-owned stacks and the `arl-compliance-BaselineCloudTrail` trail in place.
  - Protected log groups need the elevated profile.
- [ ] 3.7 **John (elevated)**: Suspend GuardDuty for the account in ARL-ITS (890884507059), in `us-gov-west-1` and `us-gov-east-1`. List the detector in each region, then stop monitoring the member. A suspended member shows as `Disabled`.

```
aws guardduty list-detectors --profile <its-elevated> --region us-gov-west-1
```

```
aws guardduty stop-monitoring-members --detector-id <detector-id> --account-ids <govcloud-id> --profile <its-elevated> --region us-gov-west-1
```

  - Repeat both commands for `us-gov-east-1`.
  - Use `CT-GlobalAdmin` Kion keys or `ARL-ITSCloudAdminRole` in 890884507059. The standard `AdministratorAccess` role is denied.
  - The commercial account also needs GuardDuty suspended in ARL-ITS (808000717462), in `us-east-1`, `us-east-2`, `us-west-1`, and `us-west-2`. Use the console if no CLI profile exists.
  - Commercial GuardDuty uses the linked commercial account number, not the GovCloud ID. Kion shows it as the linked account number on the account's detail page.
  - Open the commercial console in a separate browser window (or a private window) that is not signed in through IAM Identity Center. John's existing browser session was signed in as the `AWSReservedSSO_AdministratorAccess` role, so the console used it instead of `cloudtamer-service-role` and the SCP denied `guardduty:StopMonitoringMembers` (OEX closure, 2026-12-07). Check the role name shown in the console's account menu before you suspend anything.
  - `cloudtamer-service-role` in the commercial ARL-ITS account trusts only Kion's own service user, so it cannot be assumed from the CLI with an SSO profile. `ARL-ITSCloudAdminRole` trusts SAML from Okta and `arl-entra`, so it works only through the console.
- [ ] 3.8 **John (elevated)**: Add the GovCloud account to the exclude list of the Firewall Manager `SecurityGroup-Audit` policy (ID `ccc25d41-7711-4652-9bcb-77c8ff7fe17c`), from the admin account 890884507059. Firewall Manager then removes the `FMManagedSGContentAuditConfigRule...` Config rule. The rule is idle without a Config recorder, so this step is cosmetic and does not block closure. It came from the J9-RAG closure.
  - The console path was not found in the GovCloud console (OEX closure, 2026-12-07). Use the CLI instead. Get the live policy with `aws fms get-policy`, change only `ExcludeMap.ACCOUNT` in a copy, and send it back with `aws fms put-policy --cli-input-json file://<file>`. `put-policy` replaces the whole policy, and the file must keep the live `PolicyUpdateToken`. Regenerate it from the live policy each time.
  - `put-policy` rejects any account in the list that is no longer in the organization or is suspended. Remove closed accounts from the list in the same edit. The J9-RAG account `699132915126` was suspended and blocked the first OEX attempt, so it was dropped.
  - The exclude list now holds the accounts that are mid-closure only. Delete an account from the list once its 90-day hold ends and the account is gone from the org.
  - Run it with the `arl-its-ctglobaladmin` Kion keys profile. Delete the temporary policy copy when finished.
- [ ] 3.9 **John (manual)**: Sign in to the linked commercial account as the root user (primary account email, using a password reset). Delete any remaining stacks in all US regions except the `cloudformation-service-role` stack. Delete any S3 buckets and log groups the root user is allowed to. Cancel any paid support plan.
- [ ] 3.10 **John (manual)**: My Account, Close Account section, acknowledge the checkboxes, and click Close Account.
- [ ] 3.10a **John**: Post the standard reply on the ticket (see "Standard reply to the requester" in `aws-account-closure.md`). Fill in the hold end month from the actual closure date.
- [ ] 3.11 **Claude**: Add the project to the closure log in `aws-account-closure.md` (project, both account IDs, date initiated, expected final date 90 days out, status, and funding). Update the ticket.
- [ ] 3.12 **John**: Remove `<project>-ctglobaladmin-govcloud` and any other temporary Kion-key profile from `~/.aws/credentials`.
- [ ] 3.13 **John**: Add an Outlook reminder for 90 days out for Phase 4. Put the account, the date, and this checklist's path in the body.

## Phase 4: After the 90-day hold

- [ ] 4.1 **John (manual)**: Confirm the account shows as "Inaccessible" in Kion. Then delete it from Kion and archive the project.
- [ ] 4.2 **Claude**: Delete the StackSet instances for the closed commercial account. Use the commercial ID, not the GovCloud ID (the StackSets hold only commercial IDs). The AWS Account List in Confluence has both. If several accounts need it, pass them together in one call per StackSet, and run the calls one StackSet at a time. See "Cleanup of accounts that closed before the checklist existed" in `aws-account-closure.md` for how to find orphaned instances. Run against the ITS Shared Services commercial account, or omit `--call-as DELEGATED_ADMIN` if run from the ARLPSU org root account. Run each command for every region the StackSets are deployed in, not only `us-east-2`.

```
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Default-Roles --accounts <commercial-id> --regions us-east-2 --retain-stacks --profile <its-commercial>
```

```
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Compliance-CloudTrail --accounts <commercial-id> --regions us-east-2 --retain-stacks --profile <its-commercial>
```

```
aws cloudformation delete-stack-instances --call-as DELEGATED_ADMIN --stack-set-name ARL-Compliance-DeleteDefaultVPCs --accounts <commercial-id> --regions us-east-2 --retain-stacks --profile <its-commercial>
```

- [ ] 4.3 **Claude**: Update the closure log status to complete and close out the ticket.
