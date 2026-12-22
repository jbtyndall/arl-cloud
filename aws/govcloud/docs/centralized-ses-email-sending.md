# Centralized Amazon SES Email Sending (GovCloud)

| | |
|---|---|
| **Owner** | John Tyndall |
| **Status** | Domain verified and cross-account send tested in `ARL-ITS-Sandbox` (2026-11-29). Identity policy applied. SCP attached to `ARL-ITS-Sandbox` only. No per-message send log: one was built and dropped 2026-11-30 (item 20). Not yet in use by any team: no bounce or complaint alarms, no production access request, no real account onboarded |
| **Last updated** | 2026-12-22 |
| **Guides** | Admin: `aws/docs/admin-guide/shared-email-sending.md`. User: `aws/docs/user-guide/shared-email-sending.md` |
| **Region** | `us-gov-west-1` (AWS GovCloud US-West) |
| **Sending domain** | `aws.arl.psu.edu` |
| **Related ticket** | [IT-217679](https://help.arl.psu.edu/projects/IT/issue/IT-217679), DNS Records Request for new subdomain `aws.arl.psu.edu` (SES DKIM, MAIL FROM, and DMARC records). Submitted about 4 months ago. ITS created the six records and SES verified the domain on 2026-11-29 (Section 10) |

---

## 1. Goal

Give ARL AWS workloads one approved, auditable way to send automated email (alerts, notifications) from `@aws.arl.psu.edu`, instead of every research team setting up SES separately in each of the ~19 member accounts.

Requirements:

- One SES domain identity (`aws.arl.psu.edu`), owned by the Shared Services account (`ARL-ITS`).
- Only approved IAM roles can send. Everyone else is denied, even if they have admin in their own account.
- Outbound only. No inbound mail is received.
- Sending and configuration activity is logged and monitored.
- Operable by the SysAdmin team without software development experience.

Non-goals:

- Replacing Exchange for human email.
- Sending from `arl.psu.edu` itself.
- Marketing or bulk mail.

---

## 2. Architecture

### 2.1 Account layout

The org (`o-uwpj5760j5`) has 20 accounts, all directly under Root. There are no OUs. SCPs are enabled.

| Role in this design | Account | Profile used for discovery |
|---|---|---|
| Org management (SCPs are applied here) | ARLPSU (management) | `arlpsu-govcloud` |
| Shared Services (owns the SES identity) | `ARL-ITS` (890884507059) | `arl-its-govcloud` |
| Log archive (central CloudTrail bucket) | `ARLPSU-LogArchive` (233818600262) | `arlpsu-logarchive-govcloud` |
| Test account for SCP rollout | `ARL-ITS-Sandbox` | `arl-its-sandbox-govcloud` |
| Senders | Researcher and project accounts | `<account-name>-govcloud`. Surveyed 2026-11-23, no SES in any account (Section 4.1) |

### 2.2 Sending flow

```mermaid
flowchart LR
    subgraph Member["Member account (any of ~19)"]
        APP["Workload<br/>(Lambda, ECS, EC2)"]
        ROLE["IAM role<br/>ARL-SES-Sender-*"]
        APP --> ROLE
    end

    subgraph Shared["ARL-ITS (Shared Services)"]
        ID["SES identity<br/>aws.arl.psu.edu<br/>+ sending authorization policy"]
        CS["Configuration set<br/>event destination"]
        CW["CloudWatch metrics + alarms<br/>bounce / complaint rate"]
        ID --> CS --> CW
    end

    subgraph Mgmt["Org management account"]
        SCP["SCP: deny ses:Send*<br/>unless role matches ARL-SES-Sender-*"]
    end

    subgraph Log["Log archive"]
        CT["Central CloudTrail bucket"]
    end

    ROLE -- "SendEmail with<br/>FromEmailAddressIdentityArn" --> ID
    SCP -. "applies to all member accounts" .-> Member
    ID --> INET(("Recipients"))
    Member -. "management events" .-> CT
    Shared -. "management events" .-> CT
```

### 2.3 Controls

| # | Control | Where | Purpose |
|---|---|---|---|
| 1 | Identity sending authorization policy | `aws.arl.psu.edu` identity in `ARL-ITS` | Resource side: only org principals matching `ARL-SES-Sender-*` can use the identity |
| 2 | SCP deny on `ses:Send*` | Management account, applied to member accounts | Guardrail side: nobody outside the approved role pattern can send, regardless of local permissions |
| 3 | Role naming convention `ARL-SES-Sender-<purpose>` | Each sending account | Existing `ProtectRoles` SCP already blocks edits to `ARL-*` roles except by ITS admin roles, so researchers cannot widen a sender role |
| 4 | ~~Configuration set `arl-ses-send-log` with an event destination~~ | Dropped 2026-11-30 | Logged only sends that name the set, and nothing can force that (item 20, `ses-send-log-options.md`) |
| 5 | CloudWatch alarms | `ARL-ITS` | Alerts on bounce and complaint rates |
| 6 | CloudTrail (baseline trail) | Already in place | Logs SES management and API activity |

### 2.4 Known design risk: cross-account sending

Sending through another account's identity requires the sender to pass the identity ARN as the source ARN (`FromEmailAddressIdentityArn` in SESv2, `SourceArn` in SESv1). Application code and the SDK can do that. Some AWS services and third-party tools cannot.

Fallback if a team cannot: they publish to SNS or EventBridge in their account, and one Lambda in `ARL-ITS` sends through SES. That also gives a single point for logging and throttling. We decide this per team once we know what they actually send.

---

## 3. Discovery steps and commands

Run these in PowerShell or Git Bash. All of them are read-only. Replace the profile as needed.

Log in. All 20 GovCloud profiles share one SSO session, so one login covers every account:

```
aws sso login --sso-session arlpsu-govcloud
```

Profile names are `<account-name>-govcloud` (for example `gids-basecamp-govcloud`). The older ones keep their names: `arl-its-govcloud` (Shared Services), `arl-its-sandbox-govcloud`, `gids-nimbus-govcloud`, and `arlpsu-govcloud` (management account).

TLS inspection: ARL's firewall re-signs HTTPS traffic to AWS with `ARL WAN1 Forward Trust CA`, which chains to `ARL Root CA`. Windows trusts that CA, but AWS CLI v2 uses its own CA list, so calls can fail with `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain`. Fix it with `tools/aws-cli-tls-fix/Fix-AwsCliTls.bat` in this repo. Do not use `--no-verify-ssl`.

Confirm who you are (also the quickest test that a profile works):

```
aws sts get-caller-identity --profile arl-its-govcloud --region us-gov-west-1
```

Org and accounts (management profile):

```
aws organizations describe-organization --profile arlpsu-govcloud --region us-gov-west-1
aws organizations list-accounts --profile arlpsu-govcloud --region us-gov-west-1 --query "Accounts[].{Name:Name,Id:Id,Status:Status}" --output table
aws organizations list-policies --filter SERVICE_CONTROL_POLICY --profile arlpsu-govcloud --region us-gov-west-1
```

SES in Shared Services:

```
aws sesv2 list-email-identities --profile arl-its-govcloud --region us-gov-west-1
aws sesv2 get-email-identity --email-identity aws.arl.psu.edu --profile arl-its-govcloud --region us-gov-west-1
aws sesv2 get-account --profile arl-its-govcloud --region us-gov-west-1
aws sesv2 list-configuration-sets --profile arl-its-govcloud --region us-gov-west-1
aws sesv2 get-configuration-set-event-destinations --configuration-set-name arl-ses-send-log --profile arl-its-govcloud --region us-gov-west-1
```

Inbound check (expected to fail in GovCloud):

```
aws ses describe-active-receipt-rule-set --profile arl-its-govcloud --region us-gov-west-1
```

CloudTrail:

```
aws cloudtrail describe-trails --profile arl-its-govcloud --region us-gov-west-1
aws cloudtrail get-trail-status --name arl-compliance-BaselineCloudTrail --profile arl-its-govcloud --region us-gov-west-1
aws cloudtrail get-event-selectors --trail-name arl-compliance-BaselineCloudTrail --profile arl-its-govcloud --region us-gov-west-1
```

Survey of other accounts for existing SES usage (per account, run for both `us-gov-west-1` and `us-gov-east-1`):

```
aws sesv2 list-email-identities --profile <account-profile> --region us-gov-west-1
aws sesv2 get-account --profile <account-profile> --region us-gov-west-1
```

Read an SCP:

```
aws organizations describe-policy --policy-id <policy-id> --profile arlpsu-govcloud --region us-gov-west-1
aws organizations list-targets-for-policy --policy-id <policy-id> --profile arlpsu-govcloud --region us-gov-west-1
```

### Limits of the survey

- CloudTrail does not record individual `SendEmail` calls (to be confirmed against current SES documentation before we tell Cybersecurity this). A quiet survey shows who has set up SES, not everyone who has ever sent.
- Indirect senders (Cognito email, SMTP with IAM user credentials) will not show up as roles. The SCP would block them, which is why the survey comes before the rollout.

---

## 4. Findings so far

Captured 2026-11-22 around 22:51 UTC (`arl-its-govcloud`) and 2026-11-23 around 13:33 UTC (`arlpsu-govcloud`).

| Item | Finding |
|---|---|
| Profile for Shared Services | `arl-its-govcloud` maps to `ARL-ITS`, role `AdministratorAccess` |
| `ARL-ITS` account type | Member account (not the management account) |
| Management profile | `arlpsu-govcloud`, confirmed to be the management account |
| Accounts in org | 20, all active, no OUs |
| SCPs | `FullAWSAccess`, `ARL-Guardrails-Global` (attached at Root), `ARL-Guardrails-DenyIGW` |
| `ARL-Guardrails-Global` | Protects logging, monitoring, roles, account settings, and RAM sharing. **Contains no SES statements** |
| Domain identity `aws.arl.psu.edu` | Exists. Was `FAILED` for verification, DKIM, and MAIL FROM because the DNS records did not exist. **Verification, DKIM, and MAIL FROM are all `SUCCESS` as of 2026-11-29** after ITS created the records and the checks were retried (Section 10) |
| DKIM tokens on the identity | Match the three CNAMEs in the DNS ticket, so the ticket can be fulfilled as submitted |
| Identity sending policy | None at first (`Policies: {}`). **Applied 2026-11-23 15:23 UTC**, see Section 10 |
| SES account | Sandbox (production access not enabled). Quota 200 per 24 hours, 1 per second |
| Other identities | `aws@arl.psu.edu` and `jbt8@arl.psu.edu` (verified, likely test leftovers) |
| Configuration set | None. The send log's `arl-ses-send-log` and the console-default `my-first-configuration-set` were both removed 2026-11-30 (items 20 and 21). The identity has no default set |
| Inbound receiving | `DescribeActiveReceiptRuleSet` returned `InvalidAction` in `us-gov-west-1` |
| CloudTrail | `arl-compliance-BaselineCloudTrail`: multi-region, logging, log file validation on, management events (read and write) on, delivering to central log archive bucket, no delivery errors |

### 4.1 Org-wide SES survey

Run 2026-11-23 (13:51 UTC for `us-gov-west-1`, 14:11 UTC for `us-gov-east-1`) using one SSO profile per account (`<account-name>-govcloud`, all sharing the `arlpsu-govcloud` SSO session). Commands: `sesv2 list-email-identities` and `sesv2 get-account`, read-only.

| Result | `us-gov-west-1` | `us-gov-east-1` |
|---|---|---|
| Accounts reachable | 19 of 19 (excluding `ARL-ITS`, surveyed separately) | 20 of 20 |
| Accounts with any SES identity | 0 | 0 |
| Accounts with production access | 0 | 0 |
| Messages sent in last 24 hours | 0 | 0 |

`ARL-ITS` is the only account with SES configured in `us-gov-west-1` (Section 4 above). It has none in `us-gov-east-1`.

Conclusion: nobody in the org can send through SES today, so the SCP in Section 6.2 will not break an existing sender. This does not prove nobody has ever sent, only that nothing is configured and nothing sent in the last 24 hours.

### 4.2 How the org is built (discovered 2026-11-23)

The person who built this left no documentation, so this was worked out from the accounts. Items marked "inferred" are not confirmed.

| Area | Finding |
|---|---|
| Kion Cloud Rules (ARL-) | `ARL-Baseline` ("Global policy for all ARL accounts"), `ARL-BlockPublicS3Buckets`, `ARL-ComplianceBase`, `ARL-ComplianceTesting` ("Cloud rule for testing new compliance rules"), `ARL-SharedAMIs` (description says it must not be managed by Terraform) |
| SCPs in Kion | Kion's AWS Service Control Policies page is **empty**. Kion does not manage the SCPs |
| Where SCPs live | Created natively in AWS Organizations. No `CreatePolicy`, `UpdatePolicy`, `AttachPolicy`, or `DetachPolicy` events in the last 90 days (CloudTrail's limit), so this does not show who created them or when |
| IaC | No StackSets and no Terraform state bucket in the management account. Nothing suggests Terraform manages the SCPs. Not confirmed |
| `ARL-Baseline` vs `ARL-Guardrails-Global` | Descriptions are identical ("Global policy for all ARL accounts"). Inferred that they are related. Not confirmed |
| CloudFormation stacks in the management account | `ARL-Compliance-ConfigRecorder`, `-CloudTrail`, `-LogBuckets`, `-DeleteDefaultVPCs`, `-IAMSettings`, `-S3PublicAccessBlock`, `-EC2DefaultEncryption`, `ARL-Default-Roles`, `cloudtamer-service-role` (all created 2020-2021). Inferred to come from the Kion baseline cloud rules |
| Delegated administrator | `ARL-ITS` administers Access Analyzer, GuardDuty, Security Hub, Service Catalog, IAM Identity Center, and service-managed StackSets |
| Trusted services enabled | Access Analyzer, Artifact account sync, Firewall Manager, GuardDuty, service-managed StackSets, RAM, Security Hub, Service Catalog, IAM Identity Center |
| SCP attachments | `ARL-Guardrails-Global` and `ARL-Guardrails-DenyIGW` are attached at Root. `FullAWSAccess` is attached at Root and to each of the 20 accounts |
| SCP backups | JSON, metadata, and targets for all three SCPs exported to `aws/govcloud/scps/` in this repo on 2026-11-23 14:43 UTC |

---

## 5. Implementation plan

Each step is approved before it runs. Completed steps are crossed out. Every change to AWS is logged in Section 10.

1. ~~**Survey the other accounts** for existing SES use (Section 3).~~ Done 2026-11-23, no existing senders (Section 4.1).
2. ~~**DNS:** Cybersecurity creates the six records from the ticket. Confirm the identity moves to `SUCCESS` for verification, DKIM, and MAIL FROM.~~ Done 2026-11-29. All six records resolve publicly and all three statuses are `SUCCESS`. SES had already given up (`FAILED`), so verification had to be retried in the console (Section 10).
3. ~~**Identity policy** on `aws.arl.psu.edu` (Section 6.1).~~ Done 2026-11-23 (Section 10).
4. ~~**Event destination** on the configuration set, sent to CloudWatch. Make it the identity's default configuration set. Add alarms on bounce and complaint rate.~~ Dropped 2026-11-30. Alarms need the configuration set on every send, which nothing can force (item 20).
5. **SCP rollout** (Section 6.2):
   1. Create the policy as its own named SCP.
   2. Attach it only to `ARL-ITS-Sandbox`.
   3. Test a send from a non-approved role (must be denied).
   4. Test a send from an `ARL-SES-Sender-*` role (must work).
   5. Attach to the remaining accounts, or Root.
6. **Production access request** for SES in `ARL-ITS`, with a use case description.
7. **Tighten DMARC** from `p=none` to `p=quarantine` after reviewing clean reports.
8. **Clean up** the leftover test identities.
9. **Onboarding procedure** for researchers: create a role named `ARL-SES-Sender-<purpose>`, send using the identity ARN.

---

## 6. Design details

### 6.1 Identity sending authorization policy

Applied to `aws.arl.psu.edu` in `ARL-ITS` on 2026-11-23. The file is `aws/govcloud/ses/identity-policy-aws.arl.psu.edu.json` in this repo. The `Resource` below uses the real `ARL-ITS` account ID (890884507059).

To apply it again (SESv2 uses `create-email-identity-policy` for a new policy and `update-email-identity-policy` to change an existing one):

```
aws sesv2 create-email-identity-policy --email-identity aws.arl.psu.edu --policy-name AllowApprovedSenderRoles --policy file://aws/govcloud/ses/identity-policy-aws.arl.psu.edu.json --profile arl-its-govcloud --region us-gov-west-1
```

To remove it:

```
aws sesv2 delete-email-identity-policy --email-identity aws.arl.psu.edu --policy-name AllowApprovedSenderRoles --profile arl-its-govcloud --region us-gov-west-1
```

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowApprovedSenderRoles",
      "Effect": "Allow",
      "Principal": { "AWS": "*" },
      "Action": ["ses:SendEmail", "ses:SendRawEmail"],
      "Resource": "arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu",
      "Condition": {
        "StringEquals": { "aws:PrincipalOrgID": "o-uwpj5760j5" },
        "ArnLike": { "aws:PrincipalArn": "arn:aws-us-gov:iam::*:role/ARL-SES-Sender-*" }
      }
    }
  ]
}
```

### 6.2 SCP

Created 2026-11-23 15:45 UTC in the management account as a separate policy, `ARL-Deny-SES-Send-Except-Approved` (policy ID `p-iyjam8nn`), so it is easy to find, explain, and roll back. The file is `aws/govcloud/ses/scp-deny-ses-send-except-approved.json`, and an export of what AWS stores is in `aws/govcloud/scps/`.

**Current attachment: `ARL-ITS-Sandbox` only.** It is not attached to Root or any other account. Rolling it out further is a separate step (Section 5, step 5).

The condition uses `ArnNotLike` on `aws:PrincipalArn` with the GovCloud partition, matching the identity policy in Section 6.1. An earlier draft used `StringNotLike` on `aws:PrincipalARN` with `arn:*`.

To attach to another account, then to remove it:

```
aws organizations attach-policy --policy-id p-iyjam8nn --target-id <account-id> --profile arlpsu-govcloud --region us-gov-west-1
aws organizations detach-policy --policy-id p-iyjam8nn --target-id <account-id> --profile arlpsu-govcloud --region us-gov-west-1
```

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenySESSendingExceptApprovedRoles",
      "Effect": "Deny",
      "Action": [
        "ses:SendEmail",
        "ses:SendRawEmail",
        "ses:SendTemplatedEmail",
        "ses:SendBulkEmail",
        "ses:SendBulkTemplatedEmail",
        "ses:SendBounce",
        "ses:SendCustomVerificationEmail"
      ],
      "Resource": "*",
      "Condition": {
        "ArnNotLike": {
          "aws:PrincipalArn": "arn:aws-us-gov:iam::*:role/ARL-SES-Sender-*"
        }
      }
    }
  ]
}
```

Caveats:

- SCPs do not apply to the management account, so the management account is not covered by this control.
- This breaks any existing sender whose role does not match the pattern. The survey (Section 4.1) found no existing senders, so nothing should break, but test on `ARL-ITS-Sandbox` first.
- Create the SCP in AWS Organizations, not Kion. The existing guardrails live there and Kion's SCP page is empty (Section 4.2). Export the new SCP into `aws/govcloud/scps/` in this repo after creating it.
- The org has no OUs, so attach to individual accounts first (the sandbox account), then to Root.

### 6.3 Role naming

`ARL-SES-Sender-<purpose>`, for example `ARL-SES-Sender-Alerts`. The `ARL-` prefix also puts the role under the existing `ProtectRoles` SCP.

**Confirmed 2026-11-23 15:51 UTC:** `iam:PutRolePolicy` on `ARL-SES-Sender-Test` as the SSO `AdministratorAccess` role in `ARL-ITS-Sandbox` was denied: "explicit deny in a service control policy ... p-fk8c2yj2" (`ARL-Guardrails-Global`, the `ProtectRoles` statement). The role did not exist, so the match is on the `ARL-*` name alone. `CreateRole` is not in the denied action list, so an SSO admin can probably create an `ARL-*` role but cannot attach permissions to it, update its trust policy, or delete it (not tested). Creating one that way would leave an orphan role that only an exempt role can clean up. Do not do that.

**Originally untested, and it affects onboarding:** `ProtectRoles` denies `iam:AttachRolePolicy`, `PutRolePolicy`, `DeleteRole`, and similar actions on `ARL-*` roles, with exemptions for `ARL-ITSCloudAdminRole`, `CT-GlobalAdmin`, `cloudtamer-service-role`, `OrganizationAccountAccessRole`, `arl-compliance/*`, and `stacksets-exec-*`. The `AWSReservedSSO_AdministratorAccess_*` role is not on the list, so creating or editing a sender role as an SSO admin will probably be denied. `ARL-ITS` is the delegated StackSets administrator, so the likely onboarding path is a service-managed StackSet that creates the role in each account. Test both in `ARL-ITS-Sandbox` before promising researchers a process.

### 6.4 DNS records (from the ticket)

| Type | Name | Value |
|---|---|---|
| CNAME | `sdvfq6rvzaxwgfucu47mu3mgo4rhuawh._domainkey.aws.arl.psu.edu` | `sdvfq6rvzaxwgfucu47mu3mgo4rhuawh.dkim.amazonses.com` |
| CNAME | `4suavb7tu2l2qxoq3f2cbtdpxq5j7hdt._domainkey.aws.arl.psu.edu` | `4suavb7tu2l2qxoq3f2cbtdpxq5j7hdt.dkim.amazonses.com` |
| CNAME | `yvjcerj2xosepvjlnj4d6uqjxltslszb._domainkey.aws.arl.psu.edu` | `yvjcerj2xosepvjlnj4d6uqjxltslszb.dkim.amazonses.com` |
| MX | `bounce.aws.arl.psu.edu` | `10 feedback-smtp.us-gov-west-1.amazonses.com` |
| TXT | `bounce.aws.arl.psu.edu` | `"v=spf1 include:amazonses.com ~all"` |
| TXT | `_dmarc.aws.arl.psu.edu` | `"v=DMARC1; p=none;"` |

The MX record points at the SES bounce-feedback endpoint for the MAIL FROM subdomain. It does not accept inbound mail, and there is no MX on `aws.arl.psu.edu` itself.

---

## 7. Operations (for the SysAdmin team)

- **Add a new sender:** create an IAM role named `ARL-SES-Sender-<purpose>` in the sending account with `ses:SendEmail` and `ses:SendRawEmail` on `Resource: "*"` (SES also checks the recipient identity in the sending account, so a policy limited to the central identity ARN fails). The code must send using the `aws.arl.psu.edu` identity ARN as the source ARN. Until the account has SES production access, recipients must be verified in that account's SES.
- **Remove a sender:** delete the role.
- **Email not arriving:** check, in order, (1) the identity status in `ARL-ITS`, (2) whether SES is still in sandbox (sandbox only sends to verified addresses), (3) CloudWatch bounce and complaint metrics, (4) the sender role's name against the pattern.
- **AccessDenied on send:** the role name does not match `ARL-SES-Sender-*`, or the code is not passing the identity ARN.
- **Alarm for bounce or complaint rate:** stop the offending sender first (remove the role's SES permission), then investigate. High complaint rates can get SES sending suspended for the whole account.

---

## 8. Security evidence for Cybersecurity

Cybersecurity asked for time-stamped proof of three items. Status is current as of 2026-11-23.

### 8.1 Only approved services and roles can send

| Layer | Status | Evidence to capture |
|---|---|---|
| Identity policy | **Applied** 2026-11-23 15:23 UTC, verified by read-back at 15:23:14 UTC | Re-capture `aws sesv2 get-email-identity --email-identity aws.arl.psu.edu` showing the policy, plus the console Authorization tab, with a fresh timestamp for Damian. CloudTrail recorded `CreateEmailIdentityPolicy` by `jh.jbt8@arl.psu.edu` at 2026-11-23 15:23:14 UTC |
| SCP | **Created 2026-11-23 15:45 UTC, attached to `ARL-ITS-Sandbox` only.** Not yet enforced org-wide. CloudTrail recorded `CreatePolicy` (15:45:37 UTC) and `AttachPolicy` (15:45:39 UTC) by `jh.jbt8@arl.psu.edu`. Deny test passed (see Negative test) | Organizations console view of the SCP and its targets, plus `list-targets-for-policy`. Re-capture after it is attached more widely |
| IAM role policies | **Not done** | Policy JSON on each approved sender role |
| Negative and positive test | **Done in the sandbox** 2026-11-23 15:49 and 15:58 UTC. **Cross-account path tested** 2026-11-29 14:20 UTC (accepted for an approved role, denied for an unapproved one) | See the results below. Delivery to a real inbox from the sandbox account is not tested |

Deny test result (2026-11-23 15:49 UTC), `sesv2 send-email` as the SSO `AdministratorAccess` role:

| Account | SCP attached | Result |
|---|---|---|
| `ARL-ITS-Sandbox` | Yes | `AccessDeniedException`: not authorized to perform `ses:SendEmail` |
| `GIDS-Nimbus` (control) | No | `MessageRejected`: email address is not verified |

Allow test result (2026-11-23 15:58 UTC), same account (`ARL-ITS-Sandbox`), same call, a role named `ARL-SES-Sender-Test` that was created for the test and deleted afterward:

| Principal in `ARL-ITS-Sandbox` | Result |
|---|---|
| SSO `AdministratorAccess` role (does not match the pattern) | `AccessDeniedException`: not authorized to perform `ses:SendEmail` |
| `ARL-SES-Sender-Test` (matches the pattern) | `MessageRejected`: email address is not verified |

Both calls ran in the same account under the same SCP, and only the principal's name differed. The administrator role has full permissions, so the denial can only come from a guardrail that checks the role name, and the matching role passed it. The denial message does not name the SCP, so this is strong evidence rather than a direct statement from AWS. Detaching the SCP and repeating the call would make it conclusive.

What the 2026-11-23 test did **not** cover: the send used the sandbox account's own (nonexistent) identity, not the `ARL-ITS` identity. The 2026-11-29 test below covers that.

**Cross-account send test, 2026-11-29 (UTC).** Both roles were created in `ARL-ITS-Sandbox` (882729674333) through `OrganizationAccountAccessRole`, trusted the account root, and were deleted afterward. Every call was `sesv2 send-email` in `us-gov-west-1` with `--from-email-address test@aws.arl.psu.edu` and `--from-email-address-identity-arn arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu`.

| Time | Principal | IAM policy on the role | Recipient | Result |
|---|---|---|---|---|
| 14:10:25 | `ARL-SES-Sender-Test` | `ses:SendEmail` on the central identity ARN only | `jbt8@arl.psu.edu` | `AccessDeniedException` on `...:882729674333:identity/jbt8@arl.psu.edu`. IAM denied it because the policy did not cover the recipient identity. The identity policy and SCP were not reached, so this says nothing about them |
| 14:10:30 | `ARL-Test-NotASender` | Same | `jbt8@arl.psu.edu` | Same denial, same reason. Not a valid negative test |
| 14:19:49 | `ARL-SES-Sender-Test` | `ses:SendEmail` on `*` | `jbt8@arl.psu.edu` | `MessageRejected`: email address not verified (`jbt8@arl.psu.edu`). Authorization passed. The sandbox recipient check failed |
| 14:20:08 | `ARL-SES-Sender-Test` | `*` | `success@simulator.amazonses.com` | **Accepted.** MessageId `010a01a227ad865b-e573560e-6c5b-4e79-8135-896bc779f036-000000` |
| 14:20:13 | `ARL-Test-NotASender` | `*` | `success@simulator.amazonses.com` | **`AccessDeniedException`** on `arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu` |

What this shows: a role named `ARL-SES-Sender-*` in another account can send through the `ARL-ITS` identity, and a role with the same permissions but the wrong name cannot. The denial message does not say which control denied the second role. Both the identity policy and the SCP apply to it, so this test cannot tell them apart. Detaching the SCP, or testing in an account without it, would separate them.

What it did **not** show:
- Delivery to a real inbox from the sandbox account. The simulator accepts the message but delivers nothing.
- Which control produced the denial (see above).
- Behavior in an account without the SCP.

**Findings that change how senders are set up:**

1. **The sandbox recipient check runs in the sending account.** The 14:19:49 rejection came from the sandbox account's SES, even though `jbt8@arl.psu.edu` is verified in `ARL-ITS`. Until an account has SES production access, its senders can only send to addresses verified in that account (or to the SES mailbox simulator). A researcher who wants to send from `ARL-ITS-Sandbox` has to verify their own address in that account's SES, or the account needs production access. Not tested: whether production access granted in `ARL-ITS` covers other accounts (it probably does not) and how production access is requested for GovCloud.
2. **A sender role's IAM policy must allow more than the central identity ARN.** SES also authorizes the recipient identity in the caller's account (14:10:25). Use `Resource: "*"` for `ses:SendEmail` and `ses:SendRawEmail` in the sender role policy. The SCP and identity policy are what limit who may send.
3. **Any sender can use any `From` address at the domain.** The domain identity covers every local part, so `alerts@aws.arl.psu.edu` needs no identity of its own. Nothing in the current policy ties a role to a particular address. SES has an `ses:FromAddress` condition key that could do that. It has not been tested.

**Domain test from `ARL-ITS` itself, 2026-11-29 14:26:38 UTC.** `sesv2 send-email` from `arl-its-govcloud` with `--from-email-address alerts@aws.arl.psu.edu` to `jbt8@arl.psu.edu`. SES accepted it as MessageId `010a01a227b373d3-b72cdd06-4475-4a48-8f03-271d0225e2b3-000000`. It confirms an address with no identity of its own can be used as `From`. It does not test the cross-account path. The message reached the inbox at 14:26:43 UTC. Headers show SPF, DKIM, and DMARC all passing for `aws.arl.psu.edu` and a `bounce.aws.arl.psu.edu` envelope sender (`aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md`).

**Researcher-account test, 2026-11-29 (UTC).** `ARL-ITS-Sandbox` stands in for a researcher account. The goal was to prove the shared model end to end: a recipient verified in the sending account, a sender role locked to one From address, a real delivery through the `ARL-ITS` identity, and a blocked second From address.

| Time | Step | Result |
|---|---|---|
| 14:39:57 | Created SES email identity `jbt8@arl.psu.edu` in `ARL-ITS-Sandbox` (profile `arl-its-sandbox-govcloud`, SSO admin) | `PENDING`, then `SUCCESS` after the emailed link was clicked |
| 14:43:56 | Created role `ARL-SES-Sender-Test` through `OrganizationAccountAccessRole` (session `ses-xacct-test2`). Trust is the account root | Created |
| 14:44:01 | Attached inline policy `send-as-sandbox-only`: `ses:SendEmail` and `ses:SendRawEmail` on `*`, condition `ses:FromAddress` = `sandbox@aws.arl.psu.edu` | Attached |
| 14:44:13 | Sent as the role, From `sandbox@aws.arl.psu.edu`, To `jbt8@arl.psu.edu`, with `FromEmailAddressIdentityArn` set to the central identity | **Accepted**, MessageId `010a01a227c387c8-6650efac-a16d-465d-ab19-21767f0d3668-000000`. Received in the inbox |
| 14:44:15 | Same role, From `other@aws.arl.psu.edu` | **`AccessDeniedException`**. The error named `...:882729674333:identity/jbt8@arl.psu.edu`, not the central identity. Only the From address differed from the successful send |
| 14:44:30 | Deleted the role and policy | `list-roles` confirmed none remain |

What this shows: the researcher flow works in the sandbox. The recipient must be verified in the sending account. The `ses:FromAddress` condition stops a role from using a different address at the domain, for `SendEmail`.

What it did **not** show:
- `SendRawEmail` with the lock, or a message whose header From and envelope From differ.
- Behavior in an account that has production access.
- The denial names the recipient identity even though the cause was the From address, so the error text alone does not tell an operator which condition failed.

The identity `jbt8@arl.psu.edu` was left in the `ARL-ITS-Sandbox` SES account on purpose.

### 8.2 SES is outbound only

| Item | Status | Evidence |
|---|---|---|
| No receipt rules | Observed | `describe-active-receipt-rule-set` returned `InvalidAction` in `us-gov-west-1` (2026-11-22 ~22:51 UTC). State this as "inbound receiving is not available", not as "no rule set exists", and confirm in the SES GovCloud documentation before the final write-up |
| MX record explanation | Written | Section 6.4 |
| No MX on `aws.arl.psu.edu` | To confirm | `nslookup -type=MX aws.arl.psu.edu` after DNS is in place |

### 8.3 Logging and monitoring

| Item | Status | Evidence |
|---|---|---|
| CloudTrail enabled | **Done** | Trail `arl-compliance-BaselineCloudTrail`: multi-region, `IsLogging: true`, log file validation on, management events (All), delivered 2026-11-22 17:49 EST with no error |
| Org-wide trail | Not an org trail | The trail is account-level (`IsOrganizationTrail: false`). Confirm with the log archive team that member accounts also deliver to the central bucket |
| SES send activity | **Not available** | No per-message record. The log built on 2026-11-29 was dropped 2026-11-30 because IAM cannot require the configuration set (item 20, `ses-send-log-options.md`). CloudTrail shows who assumed a sender role. Bounce and complaint alarms are not built |
| Scope of CloudTrail for SES | Caveat | CloudTrail covers management and API activity (identity and policy changes). Per-message send monitoring comes from SES event publishing. Verify this wording against the SES documentation before sending to Damian |

### 8.4 Proof-capture checklist

For each capture, include a timestamp. In PowerShell run `Get-Date -Format o` before the command, and include it in the screenshot.

- [ ] Identity policy (CLI output and console)
- [ ] SCP content and targets (Organizations console)
- [x] Negative and positive send tests (sandbox 2026-11-23, cross-account 2026-11-29). CloudTrail lookup on 2026-11-29 found no `SendEmail` events in ARL-ITS or ARL-ITS-Sandbox (see Section 10)
- [ ] Receipt rule set check
- [ ] Trail status and event selectors
- [ ] ~~Configuration set event destination~~ Dropped with the send log (item 20)
- [ ] CloudWatch alarms on bounce and complaint rates
- [x] DNS verification (`SUCCESS` for verification, DKIM, and MAIL FROM, confirmed 2026-11-29)

---

## 9. Open items

1. ~~Survey other accounts for current SES use.~~ Done (Section 4.1). No accounts have SES identities in either GovCloud region.
2. ~~**DNS ticket** ([IT-217679](https://help.arl.psu.edu/projects/IT/issue/IT-217679)).~~ Records created and verified 2026-11-29. Tell ITS the ticket can be resolved. The evidence package is in `aws/govcloud/ses/evidence/2026-11-23/`.
3. **Confirm sender needs.** Ask the researchers what they send and how, to see whether cross-account sending works for them (Section 2.4).
4. **Production access** request for SES. The 2026-11-29 test showed the sandbox recipient check runs in the sending account (Section 8.1), so every sending account needs production access or verified recipients. Work out how that is requested and approved for GovCloud, and whether it can be done per account at scale.
5. **Test identities** `aws@arl.psu.edu` and `jbt8@arl.psu.edu`: decide whether to delete.
6. ~~**Config set name** `my-first-configuration-set`~~ Done 2026-11-30. The old set was deleted. The replacement `arl-ses-send-log` was later dropped with the send log (item 20).
7. **Management account exclusion:** SCPs do not cover it, so confirm nobody sends from there.
8. **Org trail:** confirm central CloudTrail coverage for all member accounts.
9. **Verify two SES documentation claims** (CloudTrail and `SendEmail`, GovCloud inbound limits) before telling Cybersecurity.
10. **Sender role onboarding path.** Confirmed that `ProtectRoles` blocks an SSO admin from attaching permissions to `ARL-SES-Sender-*` roles (Section 6.3). Creating the role through `OrganizationAccountAccessRole` worked (2026-11-23 15:57 UTC) and the allow test passed. `CT-GlobalAdmin` trusts only Kion's instance role in `ARL-ITS-cloudtamer` (with an external ID), so it cannot be assumed with an SSO login. **Correction 2026-12-08:** John can get a Kion STAK for the GlobalAdmin cloud access role, which gives him `CT-GlobalAdmin`, so it is usable by hand that way. See `protected-iam-roles-and-deploys.md`. `ARL-ITSCloudAdminRole` does not exist in the sandbox, so that exemption does nothing there. Still to test: onboarding through a StackSet from `ARL-ITS`, which is the process researchers would actually use.
11. **Confirm what `ARL-Baseline` deploys** in Kion, and whether it relates to `ARL-Guardrails-Global` (Section 4.2).
12. **Decide where SCP changes are tracked.** SCPs live only in AWS Organizations. Keep the exports in `aws/govcloud/scps/` current whenever one changes.
13. **Expired `ARL Root CA` certificate** (expired 2023-11-11) is still in the Windows root store on the admin workstation. Tell the team that manages workstation certificates.
14. **`ARL-ITS` can read the org's SCPs, and I do not know why.** On 2026-11-23 16:35 UTC, `describe-policy` and `list-targets-for-policy` on `p-iyjam8nn` succeeded from the `arl-its-govcloud` profile, and the console showed the SCP page with Edit, Delete, and Attach buttons. The delegated services listed for `ARL-ITS` do not include Organizations, and `describe-resource-policy` from the management account found no delegation policy. Not tested whether `ARL-ITS` can change SCPs, and it should not be tested by changing one. Find out before Cybersecurity asks who can edit the guardrails.
15. **CloudTrail log files are not KMS-encrypted** (trail details page shows SSE-KMS "Not enabled"), in addition to the trail being account-level (item 8). Both are visible in `aws/govcloud/ses/evidence/2026-11-23/08-cloudtrail-trail-details.png`.
16. ~~**Check the headers on the 2026-11-29 14:26:38 UTC test email.**~~ Done. SPF, DKIM (`d=aws.arl.psu.edu`), and DMARC passed, and the Return-Path is on `bounce.aws.arl.psu.edu`. See `aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md`. DMARC is `p=none`, so it reports but does not enforce. Decide later whether to tighten it.
17. **Decide how `From` addresses are controlled.** Any sender role can use any address at `aws.arl.psu.edu`. The 2026-11-29 researcher-account test showed `ses:FromAddress` blocks a second address for `SendEmail` (Section 8.1). Since tested (2026-11-29): `SendRawEmail` with a wrong envelope From is denied, and a raw message with a different header From was delivered with the header replaced by the envelope From (raw headers confirmed, SPF, DKIM, and DMARC pass). Still untested: SES v1 `SendRawEmail` with no `FromEmailAddress`, display-name text, and `Reply-To`. Recommended: lock each role to one address. Decide whether `alerts@aws.arl.psu.edu` replaces `aws@arl.psu.edu` as the monitoring sender (this also touches `docs/monitoring-standards.md` and the firewall stack). Leave `Reply-To` blank for alerts and add a line saying the address is unmonitored, because `aws.arl.psu.edu` has no MX and replies bounce.
18. **Find out which control denied the unapproved role** on 2026-11-29 (identity policy or SCP). Needs a test in an account without the SCP, or CloudTrail detail.
19. ~~**`stacksets-exec-*` bypass of `ProtectRoles`.**~~ Fixed at Root 2026-11-29. Any account admin could create a role with that name, attach AdministratorAccess, and get around the role protections. Details, tests, and rollback are in `guardrails-stacksets-exec-fix.md`. Not checked: CloudTrail for past use, commercial accounts, other regions.
20. **Per-message send logging: built, tested, and dropped 2026-11-30.** CloudTrail does not record `SendEmail` or `SendRawEmail`, and SES has no way to force every sender through a logging mechanism. A send that omits `ConfigurationSetName` is not logged, and the identity default set does not apply (tests 6 and 9). Nobody will name the set, so the log would be empty. The research, the build, the tests, the diagram, and the two options (senders name the set, or a Lambda wraps all sends) are in `ses-send-log-options.md`.
21. ~~**Remove the idle send log resources.**~~ Done 2026-11-30. Both StackSets, the log bucket, and the identity default set are removed (Section 10). Nothing from the send log is deployed. The templates stay in `aws/govcloud/ses/`.

---

## 10. Change log

Every change made to AWS for this project. AWS entries are in UTC. Entries follow the log format used in our applications.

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

Nimbus onboarding for the Quartermaster consumer alerts, 2026-12-22. The role was created by `Add-SesSenderRole.ps1` through `OrganizationAccountAccessRole` (run id 059a157f). The recipient was registered with the `gids-nimbus-govcloud` SSO profile. Times are local (Eastern) as printed by the script. The SCP is not attached to Nimbus:

```
[2026-12-22 13:56:22] [INFO]  Created an IAM role. Account=663684808208 (gids-nimbus) Changes=Role: (none) -> ARL-SES-Sender-Alerts PerformedBy=OrganizationAccountAccessRole
[2026-12-22 13:56:24] [INFO]  Attached an inline policy. Account=663684808208 Role=ARL-SES-Sender-Alerts Changes=Policy: (none) -> send-as-alerts (ses:FromAddress=alerts@aws.arl.psu.edu)
[2026-12-22 13:5x] [INFO]  Created an SES email identity. Identity=jbt8@arl.psu.edu Account=663684808208 Region=us-gov-west-1 Changes=Identity: (none) -> jbt8@arl.psu.edu (VerifiedForSendingStatus=false until the link in the AWS email is clicked) PerformedBy=jh.jbt8@arl.psu.edu
```
