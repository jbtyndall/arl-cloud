# Centralized SES Email Sending: Change Log

Last updated: 2026-12-22

Every change made to AWS for the shared email sending project, newest at the bottom. The design is in `centralized-ses-email-sending.md`. AWS entries are in UTC unless an entry says otherwise. Entries follow the log format used in our applications. Treat the AWS entries as the authoritative record.

```
[2026-11-23 15:21:54] [INFO]  Attempted to add a sending authorization policy to an SES identity. Failed before reaching AWS. Command=put-email-identity-policy does not exist in SESv2. No change was made
[2026-11-23 15:23:12] [INFO]  Created a sending authorization policy on an SES identity. Identity=aws.arl.psu.edu Account=890884507059 Region=us-gov-west-1 PolicyName=AllowApprovedSenderRoles Changes=Policies: (none) -> AllowApprovedSenderRoles (Allow ses:SendEmail and ses:SendRawEmail for roles matching arn:aws-us-gov:iam::*:role/ARL-SES-Sender-* in org o-uwpj5760j5) PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess
```

```
[2026-11-23 15:45:35] [INFO]  Created a Service Control Policy in AWS Organizations. PolicyName=ARL-Deny-SES-Send-Except-Approved PolicyId=p-iyjam8nn Account=117021256943 (management) Changes=SCP: (none) -> ARL-Deny-SES-Send-Except-Approved (Deny ses:Send* actions unless the caller matches arn:aws-us-gov:iam::*:role/ARL-SES-Sender-*) PerformedBy=jh.jbt8@arl.psu.edu
[2026-11-23 15:45:38] [INFO]  Attached a Service Control Policy. PolicyId=p-iyjam8nn Target=ARL-ITS-Sandbox (882729674333) Changes=Direct SCPs on target: FullAWSAccess -> FullAWSAccess, ARL-Deny-SES-Send-Except-Approved. Root and all other accounts unchanged PerformedBy=jh.jbt8@arl.psu.edu
```

```
[2026-11-23 15:51:37] [INFO]  Attempted to create an IAM role in ARL-ITS-Sandbox. Failed before any change: the trust policy had an empty principal (script bug). RoleName=ARL-SES-Sender-Test. No change was made
[2026-11-23 15:51:39] [INFO]  Attempted to add an inline policy to an IAM role in ARL-ITS-Sandbox. Denied by SCP p-fk8c2yj2 (ARL-Guardrails-Global, ProtectRoles). RoleName=ARL-SES-Sender-Test PerformedBy=jh.jbt8@arl.psu.edu. No change was made, and the role does not exist
```

The sandbox allow test. Times are when each step started. The role and its inline policy were created and deleted by the `OrganizationAccountAccessRole` session `ses-scp-test`, so CloudTrail shows those calls under that role. CloudTrail confirmed these events at 16:09 UTC (`CreateRole` 15:57:53 UTC, `PutRolePolicy` 15:57:55 UTC, `DeleteRolePolicy` 15:58:14 UTC, `DeleteRole` 15:58:16 UTC, all by session `ses-scp-test`). It also recorded the two failed attempts from 15:51 UTC under `jh.jbt8@arl.psu.edu` (`CreateRole` failed on a malformed trust policy, `PutRolePolicy` was denied by the SCP):

```
[2026-11-23 15:57:45] [INFO]  Assumed a role in ARL-ITS-Sandbox from the management account. Role=OrganizationAccountAccessRole Session=ses-scp-test Duration=900s PerformedBy=jh.jbt8@arl.psu.edu
[2026-11-23 15:57:51] [INFO]  Created an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=AllowSesSend Changes=Role: (none) -> ARL-SES-Sender-Test (trusts the SSO AdministratorAccess role; allows ses:SendEmail and ses:SendRawEmail) PerformedBy=OrganizationAccountAccessRole
[2026-11-23 15:58:12] [INFO]  Deleted an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=AllowSesSend Changes=Role: ARL-SES-Sender-Test -> (none) PerformedBy=OrganizationAccountAccessRole. Confirmed gone at 15:58:26
```

DNS verification retries. ITS created the six records from Section 6.4 on or before 2026-11-29. SES had already marked the identity `FAILED` and does not recheck on its own. The times come from CloudTrail event history:

```
[2026-11-29 13:48:39] [INFO]  Retried DKIM and domain verification on an SES identity from the console after ITS created the DNS records. Identity=aws.arl.psu.edu Account=890884507059 Region=us-gov-west-1 Changes=Verification: FAILED -> PENDING -> SUCCESS, DKIM: FAILED -> PENDING -> SUCCESS PerformedBy=jh.jbt8@arl.psu.edu CloudTrailEvent=VerifyDomainDkim
[2026-11-29 13:58:32] [INFO]  Retried the custom MAIL FROM check on an SES identity from the console by re-saving the same settings. Identity=aws.arl.psu.edu Account=890884507059 Region=us-gov-west-1 Changes=MAIL FROM status: FAILED -> SUCCESS (MailFromDomain=bounce.aws.arl.psu.edu and BehaviorOnMxFailure=USE_DEFAULT_VALUE unchanged) PerformedBy=jh.jbt8@arl.psu.edu CloudTrailEvent=PutEmailIdentityMailFromAttributes
```

Cross-account send test, 2026-11-29. The roles and policies were created and changed by the `OrganizationAccountAccessRole` session `ses-xacct-test` (assumed from the management account), so CloudTrail should show them under that session. Times are when each command ran. **Not yet confirmed in CloudTrail.** Entries marked Send are SES sends, not configuration changes, and are logged because they left AWS:

```
[2026-11-29 14:09:26] [INFO]  Created an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-via-central-identity Changes=Role: (none) -> ARL-SES-Sender-Test (trusts account 882729674333 root; allows ses:SendEmail and ses:SendRawEmail on arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:09:29] [INFO]  Created an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-Test-NotASender PolicyName=send-via-central-identity Changes=Role: (none) -> ARL-Test-NotASender (same trust and permissions as above; wrong name on purpose, negative test) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:19:37] [INFO]  Updated an IAM inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-via-central-identity Changes=Resource: arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu -> * (SES also authorizes the recipient identity in the calling account) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:19:39] [INFO]  Updated an IAM inline policy in ARL-ITS-Sandbox. RoleName=ARL-Test-NotASender PolicyName=send-via-central-identity Changes=Resource: arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu -> * PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:20:08] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Test in ARL-ITS-Sandbox through the ARL-ITS identity. From=test@aws.arl.psu.edu To=success@simulator.amazonses.com MessageId=010a01a227ad865b-e573560e-6c5b-4e79-8135-896bc779f036-000000
[2026-11-29 14:20:33] [INFO]  Deleted an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-via-central-identity Changes=Role: ARL-SES-Sender-Test -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:20:37] [INFO]  Deleted an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-Test-NotASender PolicyName=send-via-central-identity Changes=Role: ARL-Test-NotASender -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test
[2026-11-29 14:26:38] [INFO]  Send: SES accepted a message from the ARL-ITS account. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a227b373d3-b72cdd06-4475-4a48-8f03-271d0225e2b3-000000 PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess
```

Researcher-account test, 2026-11-29. Not yet confirmed in CloudTrail. Role changes were made by the `OrganizationAccountAccessRole` session `ses-xacct-test2`:

```
[2026-11-29 14:39:57] [INFO]  Created an SES email identity in ARL-ITS-Sandbox. Identity=jbt8@arl.psu.edu Account=882729674333 Region=us-gov-west-1 Changes=Identity: (none) -> jbt8@arl.psu.edu (PENDING, then SUCCESS after the link was clicked) PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess
[2026-11-29 14:43:56] [INFO]  Created an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test Changes=Role: (none) -> ARL-SES-Sender-Test (trusts account 882729674333 root) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test2
[2026-11-29 14:44:01] [INFO]  Added an inline policy to an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-as-sandbox-only Changes=Policy: (none) -> send-as-sandbox-only (ses:SendEmail and ses:SendRawEmail on *, only when ses:FromAddress = sandbox@aws.arl.psu.edu) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test2
[2026-11-29 14:44:13] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Test in ARL-ITS-Sandbox through the ARL-ITS identity. From=sandbox@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a227c387c8-6650efac-a16d-465d-ab19-21767f0d3668-000000
[2026-11-29 14:44:30] [INFO]  Deleted an IAM role and inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-as-sandbox-only Changes=Role: ARL-SES-Sender-Test -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-xacct-test2
```

Script test, 2026-11-29. `Add-SesSenderRole.ps1`, `Add-SesRecipient.ps1`, and `Undo-SesOnboarding.ps1` were run live against `ARL-ITS-Sandbox` (882729674333). Each assumed `OrganizationAccountAccessRole` from the management account (sessions `ses-onboard-9b0c0e36`, `ses-recipient-add-064fb9e0`, `ses-offboard-bff05c24`, `ses-recipient-remove-a9db2b40`). The test recipient `jbt8+sestest@arl.psu.edu` was never verified. The existing `jbt8@arl.psu.edu` identity was not touched. **CloudTrail:** only the `CreateRole` event (15:36:45 UTC, session `ses-onboard-9b0c0e36`, ARL-ITS-Sandbox) has been looked up and it matches. The other events have not been checked. Script times are UTC:

```
[2026-11-29 15:36:45] [INFO]  Created an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test Changes=Role: (none) -> ARL-SES-Sender-Test PerformedBy=OrganizationAccountAccessRole Session=ses-onboard-9b0c0e36
[2026-11-29 15:36:47] [INFO]  Added an inline policy to an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test PolicyName=send-as-sandbox Changes=Policy: (none) -> send-as-sandbox (ses:SendEmail and ses:SendRawEmail on *, only when ses:FromAddress = sandbox@aws.arl.psu.edu) PerformedBy=OrganizationAccountAccessRole Session=ses-onboard-9b0c0e36
[2026-11-29 15:36:53] [INFO]  Created an SES email identity in ARL-ITS-Sandbox. Identity=jbt8+sestest@arl.psu.edu Changes=Identity: (none) -> jbt8+sestest@arl.psu.edu (PENDING) PerformedBy=OrganizationAccountAccessRole Session=ses-recipient-add-064fb9e0
[2026-11-29 15:37:27] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Test (script-created) in ARL-ITS-Sandbox. From=sandbox@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a227f443fe-6ad98900-c74e-4f3d-9052-4e683625636e-000000 Session=ses-script-test-send
[2026-11-29 15:37:47] [INFO]  Deleted an inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test Changes=Policy: send-as-sandbox -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-offboard-bff05c24
[2026-11-29 15:37:51] [INFO]  Deleted an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Test Changes=Role: ARL-SES-Sender-Test -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-offboard-bff05c24
[2026-11-29 15:37:56] [INFO]  Deleted an SES email identity in ARL-ITS-Sandbox. Identity=jbt8+sestest@arl.psu.edu Changes=Identity: jbt8+sestest@arl.psu.edu (pending) -> (none) PerformedBy=OrganizationAccountAccessRole Session=ses-recipient-remove-a9db2b40
```

The 15:37:29 send from `other@aws.arl.psu.edu` was denied (`AccessDeniedException`, naming the recipient identity in the sending account) and changed nothing. A rerun of `Undo-SesOnboarding.ps1` logged WARN for the missing role and identity and changed nothing. A check afterward showed no `ARL-SES-Sender*` roles and only `jbt8@arl.psu.edu` in SES.

User-guide example test, 2026-11-29. `Add-SesSenderRole.ps1` created `ARL-SES-Sender-Alerts` in `ARL-ITS-Sandbox` (run ID `3477d7f0`). The exact `aws sesv2 send-email` command from the user guide was then run with that role's credentials (session `guide-example-test`). `Undo-SesOnboarding.ps1` removed the role (run ID `d6dabf68`). No recipient identity was created or removed. `jbt8@arl.psu.edu` was already verified. Times are UTC. Not yet confirmed in CloudTrail.

```
[2026-11-29 17:10:58] [INFO]  Created an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Alerts Changes=Role: (none) -> ARL-SES-Sender-Alerts PerformedBy=OrganizationAccountAccessRole
[2026-11-29 17:10:59] [INFO]  Added an inline policy to an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Alerts PolicyName=send-as-alerts Changes=Policy: (none) -> send-as-alerts (ses:FromAddress=alerts@aws.arl.psu.edu) PerformedBy=OrganizationAccountAccessRole
[2026-11-29 17:13:13] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in ARL-ITS-Sandbox. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a2284be874-782adff5-28fd-4544-9593-22cb7cb0b49a-000000 Session=guide-example-test
[2026-11-29 17:17:04] [INFO]  Deleted an inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Alerts Changes=Policy: send-as-alerts -> (none) PerformedBy=OrganizationAccountAccessRole
[2026-11-29 17:17:07] [INFO]  Deleted an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Alerts Changes=Role: ARL-SES-Sender-Alerts -> (none) PerformedBy=OrganizationAccountAccessRole
```

Two earlier attempts at 17:11:18 and 17:12:52 failed on the client side before reaching SES (an empty `AWS_PROFILE` and a trailing carriage return in the session token from `aws.exe` in Git Bash) and changed nothing.

CloudTrail lookup, 2026-11-29 about 17:05 UTC, read-only. `lookup-events` for `SendEmail` between 14:00 and 16:30 UTC returned no events in ARL-ITS (890884507059) or ARL-ITS-Sandbox. This is consistent with the Section 4 note that CloudTrail does not record individual sends, but that is still unverified against the SES documentation (item 9).

`ProtectRoles` bypass test, 2026-11-29, ARL-ITS-Sandbox, run as the SSO admin `AWSReservedSSO_AdministratorAccess` (jh.jbt8@arl.psu.edu). Times are UTC. Everything was cleaned up and a `list-roles` check afterward showed neither role:

```
[2026-11-29 17:24:38] [INFO]  Created an IAM role. Account=882729674333 Changes=Role: (none) -> stacksets-exec-test
[2026-11-29 17:24:40] [INFO]  Attached a managed policy. Role=stacksets-exec-test Changes=Policy: (none) -> AdministratorAccess
[2026-11-29 17:24:43] [INFO]  Created an IAM role. Account=882729674333 Changes=Role: (none) -> ARL-Test-Bypass
[2026-11-29 17:25:02] [INFO]  Put an inline policy. Role=ARL-Test-Bypass Changes=Policy: (none) -> t (via a stacksets-exec-test session)
[2026-11-29 17:25:04] [INFO]  Deleted an inline policy. Role=ARL-Test-Bypass Changes=Policy: t -> (none)
[2026-11-29 17:25:06] [INFO]  Deleted an IAM role. Changes=Role: ARL-Test-Bypass -> (none)
[2026-11-29 17:25:08] [INFO]  Detached a managed policy. Role=stacksets-exec-test Changes=Policy: AdministratorAccess -> (none)
[2026-11-29 17:25:10] [INFO]  Deleted an IAM role. Changes=Role: stacksets-exec-test -> (none)
```

Result: the SSO admin's `PutRolePolicy` on `ARL-Test-Bypass` at about 17:24:50 was denied by `ARL-Guardrails-Global` (p-fk8c2yj2), but the same call from a self-created `stacksets-exec-test` session succeeded. Any account administrator can bypass `ProtectRoles`, and every other statement that exempts `stacksets-exec-*`, by creating a role with that name. Not fixed yet. Proposed fix: add `arn:*:iam::*:role/stacksets-exec-*` to the `ProtectRoles` Resource list, after testing in the sandbox that StackSets still work.

`ProtectRoles` fix sandbox test, 2026-11-29, run from arlpsu-govcloud and ARL-ITS-Sandbox. Only the role creation time (17:54:40 UTC) was read from AWS. The other lines were not timestamped when run, so none is shown. Full details are in `guardrails-stacksets-exec-fix.md`:

```
[INFO]  Created an SCP. Policy=ARL-Test-Guardrails-Fix (p-m0hn0vpf) Changes=Policy: (none) -> proposed ARL-Guardrails-Global with stacksets-exec-* in ProtectRoles
[INFO]  Attached an SCP. Policy=p-m0hn0vpf Target=882729674333 (ARL-ITS-Sandbox) Changes=Attached: (none) -> yes (run by John)
[INFO]  Created an IAM role. Account=882729674333 Changes=Role: (none) -> stacksets-exec-test
[INFO]  Denied: iam:AttachRolePolicy AdministratorAccess on stacksets-exec-test, explicit deny in p-m0hn0vpf (no change)
[INFO]  Created a StackSet. Name=ARL-Test-StackSet-ScpFix Changes=StackSet: (none) -> SERVICE_MANAGED, one SSM parameter
[INFO]  Created a stack instance. Account=882729674333 Region=us-gov-west-1 Changes=Instance: (none) -> CURRENT
[INFO]  Created an IAM role (by CloudFormation). Account=882729674333 Changes=Role: (none) -> stacksets-exec-aab626f64623152e815ce20edd8065c0 with AdministratorAccess, created 17:54:40 UTC
[INFO]  Updated a StackSet. Name=ARL-Test-StackSet-ScpFix Changes=Parameter /arl-test/stackset-scp-test: v1 -> v2
[INFO]  Deleted a stack instance and the StackSet. Name=ARL-Test-StackSet-ScpFix Changes=StackSet: ARL-Test-StackSet-ScpFix -> (none)
[INFO]  Detached an SCP. Policy=p-m0hn0vpf Target=882729674333 Changes=Attached: yes -> (none) (run by Claude)
[INFO]  Deleted an SCP. Policy=p-m0hn0vpf Changes=Policy: ARL-Test-Guardrails-Fix -> (none)
[INFO]  Deleted an IAM role. Account=882729674333 Changes=Role: stacksets-exec-test -> (none)
```

Root rollout, same day, run from arlpsu-govcloud (times not captured):

```
[INFO]  Deleted an IAM role. Account=882729674333 Changes=Role: stacksets-exec-aab626f64623152e815ce20edd8065c0 -> (none) (AdministratorAccess detached first)
[INFO]  Updated an SCP. Policy=ARL-Guardrails-Global (p-fk8c2yj2) Target=Root Changes=ProtectRoles Resource: (no stacksets-exec-*) -> added arn:*:iam::*:role/stacksets-exec-*
[INFO]  Created an IAM role. Account=882729674333 Changes=Role: (none) -> stacksets-exec-test (retest)
[INFO]  Denied: iam:AttachRolePolicy AdministratorAccess on stacksets-exec-test at Root (no change)
```

`stacksets-exec-test` is still in the sandbox and needs deleting with `OrganizationAccountAccessRole`. `stacksets-exec-aab626…` was deleted, then recreated by StackSets on the next deployment, so it is a normal per-account role and should be left alone.

StackSet sender role test, same day, ARL-ITS-Sandbox, Root fix live (times not captured):

```
[INFO]  Created a StackSet. Name=ARL-Test-SesSenderRole Changes=StackSet: (none) -> ses-sender-role-stackset.yaml, SenderName=StackSetTest, FromAddress=stackset-test@aws.arl.psu.edu
[INFO]  Created a stack instance. Account=882729674333 Changes=Role: (none) -> ARL-SES-Sender-StackSetTest
[INFO]  Denied (no change): PutRolePolicy, AttachRolePolicy, UpdateAssumeRolePolicy, DeleteRole on ARL-SES-Sender-StackSetTest as the SSO admin
[INFO]  Updated a stack directly. Stack=StackSet-ARL-Test-SesSenderRole-609b489f-... Changes=FromAddress: stackset-test@ -> anything@ (accepted, then UPDATE_ROLLBACK_FAILED, role unchanged)
[INFO]  Denied (no change): DeleteStack on the StackSet's stack (ValidationError)
[INFO]  Deleted the stack instance and the StackSet. Changes=Role: ARL-SES-Sender-StackSetTest -> (none)
```

Result: with the fix attached to the sandbox, the bypass is denied, and a service-managed StackSet still creates and updates. The StackSets service created `stacksets-exec-<hash>` and attached AdministratorAccess even with the fix attached, so the exemption is not needed to create it. The role `stacksets-exec-aab626f64623152e815ce20edd8065c0` was left in the sandbox. Root was not changed.

StackSet and From lock test, 2026-11-29, ARL-ITS-Sandbox, run as the SSO admin from arlpsu-govcloud. Times are approximate (about 20:35 to 20:50 UTC). Per-step seconds were not captured, so none are shown:

```
[2026-11-29 20:35] [INFO]  Created a StackSet. StackSet=ARL-SES-Sender-Test Account=117021256943 Changes=StackSet: (none) -> ARL-SES-Sender-Test (SERVICE_MANAGED, SenderName=Test, FromAddress=test@aws.arl.psu.edu)
[2026-11-29 20:36] [INFO]  Created a stack instance. StackSet=ARL-SES-Sender-Test Target=ARL-ITS-Sandbox (882729674333) Region=us-gov-west-1 Changes=Instance: (none) -> CURRENT. CloudFormation created role ARL-SES-Sender-Test
[2026-11-29 20:38] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Test. From=test@aws.arl.psu.edu To=jbt8@arl.psu.edu (SendEmail, matching From)
[2026-11-29 20:39] [INFO]  Send: SES accepted a raw message from ARL-SES-Sender-Test. Envelope From=test@aws.arl.psu.edu, header From=other@aws.arl.psu.edu To=jbt8@arl.psu.edu
[2026-11-29 20:41] [INFO]  Updated a StackSet. StackSet=ARL-SES-Sender-Test Changes=FromAddress: test@aws.arl.psu.edu -> test2@aws.arl.psu.edu. Role condition ses:FromAddress confirmed test2@aws.arl.psu.edu
[2026-11-29 20:43] [INFO]  Send: SES accepted a raw message from ARL-SES-Sender-Test. Envelope From=test2@aws.arl.psu.edu, header From=president@psu.edu To=jbt8@arl.psu.edu
[2026-11-29 20:47] [INFO]  Deleted a stack instance and the StackSet. StackSet=ARL-SES-Sender-Test Changes=ARL-SES-Sender-Test -> (none). Role ARL-SES-Sender-Test confirmed gone
```

Result: `SendEmail` and `SendRawEmail` with a non-matching `--from-email-address` were denied. Two raw messages whose header From differed from the envelope From (`other@aws.arl.psu.edu`, and `president@psu.edu`) were accepted by SES, but the recipient's inbox (Outlook, checked by John) showed the envelope From (`test@` and `test2@aws.arl.psu.edu`). SES replaced the header From, so the lock held. An earlier version of this note called it a hole. That was wrong. Not checked: the raw headers of those two messages, and other mail clients.

Scripted-path test and `-DetachScp`, 2026-11-29, ARL-ITS-Sandbox, from the management account. Times are UTC and come from the script output. The auto-mode classifier blocked the first attempt. John approved the retry:

```
[2026-11-29 20:58:01] [INFO]  Created an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Scripted Changes=Role: (none) -> ARL-SES-Sender-Scripted
[2026-11-29 20:58:03] [INFO]  Attached an inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Scripted Changes=Policy: (none) -> send-as-scripted (ses:FromAddress=scripted@aws.arl.psu.edu)
[2026-11-29 20:58:09] [INFO]  Deleted an inline policy in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Scripted Changes=Policy: send-as-scripted -> (none)
[2026-11-29 20:58:13] [INFO]  Deleted an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-Scripted Changes=Role: ARL-SES-Sender-Scripted -> (none)
[2026-11-29 20:58:16] [INFO]  Detached a Service Control Policy. PolicyId=p-iyjam8nn Target=882729674333 Changes=SCP attachment: p-iyjam8nn -> (none)
```

The SCP was re-attached right after (the attach time was not captured, about 20:59):

```
[2026-11-29 20:59] [INFO]  Attached a Service Control Policy. PolicyId=p-iyjam8nn Target=ARL-ITS-Sandbox (882729674333) Changes=Direct SCPs on target: FullAWSAccess -> FullAWSAccess, ARL-Deny-SES-Send-Except-Approved. Confirmed with list-targets-for-policy
```

Failed and denied attempts on 2026-11-29 changed nothing: sends at 14:10:25, 14:10:30, 14:19:49, 14:20:13, and 14:44:15 (Section 8.1). The first round of role deletions was confirmed by a `list-roles` query at about 14:20:40 that returned no `ARL-SES-Sender*` or `ARL-Test*` roles. The 14:44:30 deletion was confirmed the same way.

Send log build and test, 2026-11-29 (about 21:30 to 23:45 UTC), run as the SSO admin from arlpsu-govcloud. Only the times shown were read from AWS. The rest were not captured. Item 20 has the design:

```
[INFO]  Created a StackSet. StackSet=ARL-SES-Send-Log Account=117021256943 Changes=StackSet: (none) -> ARL-SES-Send-Log (SERVICE_MANAGED, ses-send-log.yaml, RetentionDays=365)
[INFO]  Created a stack instance. StackSet=ARL-SES-Send-Log Target=ARL-ITS (890884507059) Changes=Instance: (none) -> CURRENT. Created bucket arl-ses-send-events-890884507059-us-gov-west-1, log group /arl/ses-send-events-firehose, roles ARL-SES-Events-S3 and ARL-SES-Events-Firehose, Firehose stream arl-ses-send-events, configuration set arl-ses-send-log
[INFO]  Updated an SES email identity in ARL-ITS. Identity=aws.arl.psu.edu Changes=Default configuration set: my-first-configuration-set -> arl-ses-send-log
[INFO]  Created an IAM role in ARL-ITS-Sandbox. RoleName=ARL-SES-Sender-LogTest PolicyName=send-as-logtest Changes=Role: (none) -> ARL-SES-Sender-LogTest (ses:FromAddress=logtest@aws.arl.psu.edu) (script-created)
[INFO]  Send: SES accepted a message from ARL-SES-Sender-LogTest in ARL-ITS-Sandbox. From=logtest@aws.arl.psu.edu To=jbt8@arl.psu.edu (test 6, no configuration set named, nothing was logged)
[INFO]  Put a test record on the Firehose stream arl-ses-send-events in ARL-ITS. Changes=Object created in the log bucket at events/year=2026/month=11/day=29/arl-ses-send-events-1-2026-11-29-21-51-41-37f0a0e9-d5b2-4a7a-9daa-46d7ad2e6b9b
[INFO]  Failed send (test 7): ConfigurationSetName=arl-ses-send-log from ARL-ITS-Sandbox. Configuration set does not exist in the sending account. No mail was sent
[INFO]  Updated a StackSet. StackSet=ARL-SES-Send-Log Target=ARL-ITS (890884507059) Changes=Added parameter OrganizationId (o-uwpj5760j5), event bus arl-ses-send-events (policy: events:PutEvents for the organization), role ARL-SES-Events-Bus-Firehose, rule ARL-SES-Send-Events-To-Firehose. Operation 0ff6cb92-5863-44e8-b501-8b7be36551bd SUCCEEDED
[INFO]  Created a StackSet. StackSet=ARL-SES-Send-Log-Forwarder Account=117021256943 Changes=StackSet: (none) -> ARL-SES-Send-Log-Forwarder (SERVICE_MANAGED, ses-send-log-forwarder.yaml)
[INFO]  Created a stack instance. StackSet=ARL-SES-Send-Log-Forwarder Target=ARL-ITS-Sandbox (882729674333) Changes=Instance: (none) -> CURRENT. Created configuration set arl-ses-send-log with destination send-events-to-eventbridge, role ARL-SES-Events-Forward, rule ARL-SES-Send-Events-Forward. Operation 548a6319-65b4-40f6-8dca-9ba607ffb0f7 SUCCEEDED
[2026-11-29 23:39:57] [INFO]  Assumed a role in ARL-ITS-Sandbox. Role=ARL-SES-Sender-LogTest Session=logtest-option1 PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess CloudTrailEvent=AssumeRole (confirmed)
[2026-11-29 23:39:59] [INFO]  Send: SES accepted a message from ARL-SES-Sender-LogTest in ARL-ITS-Sandbox with ConfigurationSetName=arl-ses-send-log. From=logtest@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a229ae03a9-7daefbed-2987-408f-ba35-a6f7c60bcfeb-000000 Session=logtest-option1 (test 8)
```

Result of test 8: Send and Delivery records for that message ID reached the ARL-ITS bucket (object `events/year=2026/month=11/day=29/arl-ses-send-events-1-2026-11-29-23-40-00-86631cc7-d8f8-4e01-afc3-b0ba63d9833e`). The first StackSet creation (`ARL-SES-Send-Log`) and the identity change are listed from the session record. Times were not captured, and the failed, no-change sends are not timed.

Send log test cleanup, 2026-11-30, run by John and Claude from the admin workstation:

```
[2026-11-30 12:14:11] [INFO]  Deleted an inline policy. Account=882729674333 Role=ARL-SES-Sender-LogTest Changes=Policy: send-as-logtest -> (none)
[2026-11-30 12:14:14] [INFO]  Deleted an IAM role. Account=882729674333 Changes=Role: ARL-SES-Sender-LogTest -> (none)
[INFO]  Deleted an SES configuration set in ARL-ITS. ConfigurationSet=my-first-configuration-set (reputation metrics on, no event destinations, unused since the identity default moved to arl-ses-send-log). Time not captured
[INFO]  Deleted 2 test objects from the log bucket arl-ses-send-events-890884507059-us-gov-west-1 (ARL-ITS). Changes=events/year=2026/month=11/day=29/ (2 objects from tests 6 and 8) -> (none). Time not captured
```

Send log default-set re-test and removal from the docs, 2026-11-30, run by John and Claude from the admin workstation. Times are UTC and come from the script output and the send command:

```
[2026-11-30 13:42:12] [INFO] Created an IAM role. Account=882729674333 Changes=Role: (none) -> ARL-SES-Sender-LogTest
[2026-11-30 13:42:13] [INFO] Attached an inline policy. Account=882729674333 Role=ARL-SES-Sender-LogTest Changes=Policy: (none) -> send-as-logtest (ses:FromAddress=logtest@aws.arl.psu.edu)
[2026-11-30 13:49:09] [INFO] Send (test 9): SES accepted a message from ARL-SES-Sender-LogTest in ARL-ITS-Sandbox with the identity ARN and no configuration set. From=logtest@aws.arl.psu.edu To=success@simulator.amazonses.com MessageId=010a01a22cb77b96-22003c95-9502-47b5-8de7-76c902ee3918-000000 Session=logtest-nocfgset
[2026-11-30 14:01:49] [INFO] Deleted an inline policy. Account=882729674333 Role=ARL-SES-Sender-LogTest Changes=Policy: send-as-logtest -> (none)
[2026-11-30 14:01:52] [INFO] Deleted an IAM role. Account=882729674333 Changes=Role: ARL-SES-Sender-LogTest -> (none)
```

Result of test 9: the bucket held no records for that message ID after 10 minutes of polling every 30 seconds. A listing of `events/` afterward showed no objects. The identity default set is not applied to this kind of send. No AWS resource was changed except the role above. The admin guide, user guide, and this document were edited to remove the send log, and the diagram and the research moved to `ses-send-log-options.md`. The cleanup entries follow.

Send log removal, 2026-11-30, run by John and Claude from the admin workstation. Operation IDs are from CloudFormation. Times were not captured:

```
[INFO]  Updated an SES email identity in ARL-ITS. Identity=aws.arl.psu.edu Changes=Default configuration set: arl-ses-send-log -> (none)
[INFO]  Deleted a stack instance. StackSet=ARL-SES-Send-Log-Forwarder Target=ARL-ITS-Sandbox (882729674333) Changes=Instance: CURRENT -> (none). Removed configuration set arl-ses-send-log, role ARL-SES-Events-Forward, rule ARL-SES-Send-Events-Forward. Operation 8b46a943-8253-42d3-b099-ec9e5d8cb3b1 SUCCEEDED
[INFO]  Deleted a StackSet. StackSet=ARL-SES-Send-Log-Forwarder Account=117021256943 Changes=StackSet: ARL-SES-Send-Log-Forwarder -> (none)
[INFO]  Deleted a stack instance. StackSet=ARL-SES-Send-Log Target=ARL-ITS (890884507059) Changes=Instance: CURRENT -> (none). Removed Firehose stream arl-ses-send-events, event bus arl-ses-send-events, roles ARL-SES-Events-S3, ARL-SES-Events-Firehose and ARL-SES-Events-Bus-Firehose, rule ARL-SES-Send-Events-To-Firehose, log group /arl/ses-send-events-firehose, configuration set arl-ses-send-log. Operation 8ba4e394-0bbe-4a16-bb9c-e751f6d27314 SUCCEEDED
[INFO]  Deleted a StackSet. StackSet=ARL-SES-Send-Log Account=117021256943 Changes=StackSet: ARL-SES-Send-Log -> (none)
[INFO]  Deleted an S3 bucket in ARL-ITS. Bucket=arl-ses-send-events-890884507059-us-gov-west-1 Changes=Bucket: (empty, no objects or versions) -> (none). Retained by the stack, so deleted by hand. Confirmed 404 afterward
```

Checked afterward in both accounts: no `ARL-SES-Events*` roles, no Firehose streams, no custom event bus, no `/arl/ses*` log group, no SES configuration sets in the sandbox, and no SES stacks. ARL-ITS shows only the `default` event bus. ARL-ITS configuration sets were not listed after the change, so that is checked only through the identity reading `null`.

Local-only changes on the admin workstation (not AWS). These times are **local (Eastern)**, not UTC, and only the backup time is exact. The others are approximate, so no seconds are shown:

```
[2026-11-23 08:51] [INFO]  Backed up the AWS CLI config. Path=C:\Users\jbt8\.aws\config.bak-20261123-085107
[2026-11-23 08:51] [INFO]  Updated the AWS CLI config. Changes=3 profiles (arl-its-sandbox-govcloud, gids-nimbus-govcloud, arl-its-govcloud) sso_session -> arlpsu-govcloud; added 16 profiles named <account-name>-govcloud
[2026-11-23 09:40] [INFO]  Created the combined CA bundle and set the user environment variable AWS_CA_BUNDLE. Path=C:\Users\jbt8\.aws\ca-bundle.pem Changes=AWS_CA_BUNDLE: (unset) -> C:\Users\jbt8\.aws\ca-bundle.pem
```

Treat the AWS entries as the authoritative record.

Nimbus (account 663684808208) sender role and recipient, 2026-12-22. Times in the first two entries come from the script output (Eastern). The StackSet calls were not timestamped. The role was first created with `Add-SesSenderRole.ps1`, removed, then created and removed again with a StackSet in `arlpsu-govcloud`. The last two removals ran before John approved them:

```
[2026-12-22 13:56:22] [INFO]  Created an IAM role. Account=663684808208 Changes=Role: (none) -> ARL-SES-Sender-Alerts PerformedBy=OrganizationAccountAccessRole
[2026-12-22 13:56:24] [INFO]  Attached an inline policy. Account=663684808208 Role=ARL-SES-Sender-Alerts Changes=Policy: (none) -> send-as-alerts (ses:FromAddress=alerts@aws.arl.psu.edu)
[2026-12-22] [INFO]  Created an SES email identity. Identity=jbt8@arl.psu.edu Account=663684808208 Region=us-gov-west-1 Changes=Identity: (none) -> jbt8@arl.psu.edu (verified after the link was clicked) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in Nimbus through the ARL-ITS identity. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e3684c3-7f5774d9-30d1-4a74-b155-147ae70c0066-000000 Session=ses-enable-test
[2026-12-22 14:45:55] [INFO]  Deleted an inline policy. Account=663684808208 Role=ARL-SES-Sender-Alerts Changes=Policy: send-as-alerts -> (none) PerformedBy=OrganizationAccountAccessRole
[2026-12-22 14:45:58] [INFO]  Deleted an IAM role. Account=663684808208 Changes=Role: ARL-SES-Sender-Alerts -> (none)
[2026-12-22] [INFO]  Created a StackSet. StackSet=ARL-SES-Sender-Alerts Account=117021256943 (management) Changes=StackSet: (none) -> ARL-SES-Sender-Alerts (SenderName=Alerts FromAddress=alerts@aws.arl.psu.edu, SERVICE_MANAGED, auto-deployment off) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22] [INFO]  Created a stack instance. StackSet=ARL-SES-Sender-Alerts OperationId=d6a2468e-9693-4e2b-9183-bcc1b5582167 Targets=OU r-tgcj, Intersection, account 663684808208 Region=us-gov-west-1 Changes=Role: (none) -> ARL-SES-Sender-Alerts (CURRENT) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts (StackSet-created) in Nimbus through the ARL-ITS identity. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e38ad33-e60a108a-b86e-40ee-b145-1f934b6247ec-000000 Session=ses-stackset-test
[2026-12-22] [INFO]  Deleted a stack instance. StackSet=ARL-SES-Sender-Alerts OperationId=3bdf59ef-8370-4d35-9c27-14f4512e70d9 Account=663684808208 RetainStacks=false Changes=Role: ARL-SES-Sender-Alerts -> (none). Confirmed gone (NoSuchEntity) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22] [INFO]  Deleted a StackSet. StackSet=ARL-SES-Sender-Alerts Account=117021256943 (management) Changes=StackSet: ARL-SES-Sender-Alerts -> (none) PerformedBy=jh.jbt8@arl.psu.edu
```

State after these entries: Nimbus has no `ARL-SES-Sender-Alerts` role and `jbt8@arl.psu.edu` is a verified recipient there. Nothing was created in ARL-ITS, and the SCP is not attached to Nimbus.

StackSet from `ARL-ITS` as delegated administrator, 2026-12-22, ARL-ITS-Sandbox. First run of this path. Profile `arl-its-govcloud`, `--call-as DELEGATED_ADMIN`. Times are UTC. The role was assumed with session `its-stackset-test`:

```
[2026-12-22 15:56:37] [INFO]  Created a StackSet. StackSet=ARL-SES-Sender-Alerts StackSetId=c76fba15-4db9-4645-ad23-5efaeaf41189 Changes=StackSet: (none) -> ARL-SES-Sender-Alerts (SenderName=Alerts FromAddress=alerts@aws.arl.psu.edu, SERVICE_MANAGED, auto-deployment off) PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess Account=890884507059
[2026-12-22 15:56:50] [INFO]  Created a stack instance. StackSet=ARL-SES-Sender-Alerts OperationId=d7311e00-75d3-4bfb-b81c-2a056601c254 Targets=OU r-tgcj, Intersection, account 882729674333 Region=us-gov-west-1 Changes=Role: (none) -> ARL-SES-Sender-Alerts (CURRENT, created 15:57:01) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22 15:57:47] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in ARL-ITS-Sandbox through the ARL-ITS identity. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e7924b1-a063fc0a-e9ec-4e2c-b5c8-c95d6d2b2d90-000000 Session=its-stackset-test
[2026-12-22 15:58:00] [INFO]  Deleted a stack instance. StackSet=ARL-SES-Sender-Alerts OperationId=b8dcdb84-6479-433a-bcc0-f0e07730aff7 Account=882729674333 RetainStacks=false Changes=Role: ARL-SES-Sender-Alerts -> (none) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22] [INFO]  Deleted a StackSet. StackSet=ARL-SES-Sender-Alerts Account=890884507059 Changes=StackSet: ARL-SES-Sender-Alerts -> (none) PerformedBy=jh.jbt8@arl.psu.edu
```

Denied attempts changed nothing. At 15:57 the SSO administrator's `PutRolePolicy` and `DeleteRole` on `ARL-SES-Sender-Alerts` were denied (`AccessDenied`). At 15:57:49 a send from `other@aws.arl.psu.edu` as the role was denied (`AccessDeniedException`). Afterward `list-roles` in ARL-ITS-Sandbox showed no `ARL-SES-*` role, and no ACTIVE StackSets exist in the delegated administrator view. The message delivery to the inbox was not checked.

GIDS-Nimbus (663684808208) onboarded, 2026-12-22. Created and deployed from `ARL-ITS` with `arl-its-govcloud` and `--call-as DELEGATED_ADMIN`. This stays deployed. The SCP is not attached to Nimbus. Times are UTC:

```
[2026-12-22 16:00:50] [INFO]  Created a StackSet. StackSet=ARL-SES-Sender-Alerts StackSetId=7a7a85f5-af2c-4c2f-88bf-5520e3616994 Changes=StackSet: (none) -> ARL-SES-Sender-Alerts (SenderName=Alerts FromAddress=alerts@aws.arl.psu.edu, SERVICE_MANAGED, auto-deployment off) PerformedBy=jh.jbt8@arl.psu.edu Account=890884507059
[2026-12-22 16:00:53] [INFO]  Created a stack instance. StackSet=ARL-SES-Sender-Alerts OperationId=0bb2159a-125f-4fb1-b3cb-d335dd89627e Targets=OU r-tgcj, Intersection, account 663684808208 Region=us-gov-west-1 Changes=Role: (none) -> ARL-SES-Sender-Alerts (CURRENT, created 16:01:03) PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22 16:01:46] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in GIDS-Nimbus through the ARL-ITS identity. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e7ccb2b-b7f277dc-2bbd-470d-8609-641f845dfd8f-000000 Session=nimbus-onboard-test
```

Description wording update, 2026-12-22, GIDS-Nimbus. John approved the new text. The template `Description` is now "Enables SES email sending from one approved address. Managed by ARL ITS." The role `Description` is now "Enables SES email sending from ${FromAddress}. Managed by ARL ITS." Run from `ARL-ITS` with `update-stack-set`. This is the first `update-stack-set` from `ARL-ITS`:

```
[2026-12-22 16:09:55] [INFO]  Updated a StackSet. StackSet=ARL-SES-Sender-Alerts OperationId=87d9ad6e-21d6-4d4e-a3c5-00ca2fe43f26 Changes=Template Description: "Shared Email Sending sender role. Creates ARL-SES-Sender-<SenderName> ... Deploy as a service-managed StackSet from arlpsu-govcloud. See aws/docs/admin-guide/shared-email-sending.md." -> "Enables SES email sending from one approved address. Managed by ARL ITS."; Role Description: "Shared Email Sending. Send as the locked From address through the ARL-ITS SES identity." -> "Enables SES email sending from alerts@aws.arl.psu.edu. Managed by ARL ITS." Target=GIDS-Nimbus (663684808208) SUCCEEDED, instance CURRENT, stack UPDATE_COMPLETE PerformedBy=jh.jbt8@arl.psu.edu
[2026-12-22 16:10:35] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in GIDS-Nimbus through the ARL-ITS identity. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e84de6a-96ce8d1c-d3a6-46d9-94fd-2db4a87ec74e-000000 Session=nimbus-update-test
```

SCP attach attempt from `ARL-ITS`, 2026-12-22. Tests whether `ARL-ITS` can attach an SCP (design doc item 13). The organization has no delegation policy (`describe-resource-policy` returned `ResourcePolicyNotFoundException` from `ARLPSU` and `ARL-ITS`):

```
[2026-12-22 16:13:03] [INFO]  Attempted to attach a Service Control Policy from ARL-ITS. Denied (AccessDeniedException). PolicyId=p-iyjam8nn Target=GIDS-Nimbus (663684808208) PerformedBy=jh.jbt8@arl.psu.edu Role=AWSReservedSSO_AdministratorAccess Account=890884507059. No change was made. The policy is still attached to ARL-ITS-Sandbox only
```

SCP attached to GIDS-Nimbus, 2026-12-22. The attach from `ARL-ITS` was denied (see above), so John asked Claude to run it as `CT-GlobalAdmin` in `ARLPSU` (117021256943). Claude generated the STAK through the Kion API (`POST /v3/temporary-credentials/cloud-access-role`, `GlobalAdmin`, at about 16:14 UTC, kept in environment variables only, never written to a file) and ran the attach. The export `aws/govcloud/scps/ARL-Deny-SES-Send-Except-Approved.targets.json` was updated:

```
[2026-12-22 16:14:36] [INFO]  Attached a Service Control Policy. PolicyId=p-iyjam8nn Target=GIDS-Nimbus (663684808208) Changes=Targets: ARL-ITS-Sandbox -> ARL-ITS-Sandbox, GIDS-Nimbus PerformedBy=CT-GlobalAdmin (Kion STAK, requested by jh.jbt8@arl.psu.edu) Account=117021256943
[2026-12-22 16:14:50] [INFO]  Attempted a send in GIDS-Nimbus as the SSO AdministratorAccess role (not an approved role). Denied (AccessDeniedException). From=alerts@aws.arl.psu.edu No change was made
[2026-12-22 16:14:54] [INFO]  Send: SES accepted a message from ARL-SES-Sender-Alerts in GIDS-Nimbus with the SCP attached. From=alerts@aws.arl.psu.edu To=jbt8@arl.psu.edu MessageId=010a01a29e88d257-d81b36a6-bc57-4495-8eac-c14c42980252-000000 Session=nimbus-scp-test
```
