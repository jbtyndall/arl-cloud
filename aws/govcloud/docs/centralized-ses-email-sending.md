# Centralized Amazon SES Email Sending (GovCloud)

| | |
|---|---|
| **Owner** | John Tyndall |
| **Last updated** | 2026-12-22 |
| **Status** | Built and tested in `ARL-ITS-Sandbox`. `GIDS-Nimbus` is onboarded and has sent a test message. No team sends real mail yet. See Section 4 |
| **Region** | `us-gov-west-1` (AWS GovCloud US-West) |
| **Sending domain** | `aws.arl.psu.edu` |
| **Guides** | Admin: `aws/docs/admin-guide/shared-email-sending.md`. User: `aws/docs/user-guide/shared-email-sending.md` |
| **Change log** | `centralized-ses-email-sending-change-log.md` (every write to AWS) |
| **DNS ticket** | [IT-217679](https://help.arl.psu.edu/projects/IT/issue/IT-217679). ITS created the six records and SES verified the domain on 2026-11-29 |

## How to read this document

| If you want | Read |
|---|---|
| The idea in one page | Sections 1 and 2 |
| To add a sending account | Section 3, then the admin guide |
| To know what works and what was never tested | Section 4 |
| Why it was built this way | Section 5 |
| What is left to do | Section 6 |
| Policy text, DNS records, org facts | Section 7 |
| Evidence for Cybersecurity | Section 8 |
| Read-only discovery commands | Section 9 |

---

## 1. Summary

ARL workloads in our AWS GovCloud accounts need to send automated email: alerts, job notifications, reports. Amazon SES does the sending, but each SES setup needs a verified domain, DKIM keys, and DNS records. Doing that in 19 member accounts would give us 19 copies of the same setup and no owner.

So we set up the domain once. `aws.arl.psu.edu` is verified in one account, `ARL-ITS`. Any other account in the organization sends as an address at that domain by assuming a role named `ARL-SES-Sender-<name>`. That role is created for them by a CloudFormation StackSet that we run from `ARL-ITS`. The sending account never touches DNS, DKIM, or the identity.

Goals:

- One SES domain identity, owned by `ARL-ITS`.
- Only approved roles can send, even if the caller is an administrator in their own account.
- Each role can send as one From address only.
- Outbound only. No inbound mail.
- The SysAdmin team can operate it without writing code.

Non-goals: replacing Exchange for human email, sending from `arl.psu.edu` itself, marketing or bulk mail.

What it does not give us, and we decided to live with for now: a record of individual messages, and bounce or complaint alarms. See Section 5, decision 7.

---

## 2. How it works

![Centralized SES email sending](images/centralized-ses-email-sending-architecture.png)

The picture is editable. The `.drawio` file is next to the PNG, and the PNG has the diagram embedded.

### 2.1 The accounts

| Account | Role in this design |
|---|---|
| `ARLPSU` (117021256943) | The organization's management account. Holds the two SCPs in the diagram. Only this account can attach or detach an SCP. SCPs do not apply to it |
| `ARL-ITS` (890884507059) | Owns the SES domain identity, its identity policy, and the sender-role StackSets. It is the delegated administrator for service-managed StackSets |
| Sending account (any of the other 19) | Holds the workload, the `ARL-SES-Sender-<name>` role, and any recipient identities. `ARL-ITS-Sandbox` (882729674333) is the test account |

### 2.2 How a message is sent (steps 1 to 3 in the diagram)

1. **Assume role.** The workload assumes `ARL-SES-Sender-<name>` in its own account. The role trusts its own account, so anyone in that account who has `sts:AssumeRole` permission on it can use it. The sending account decides who that is. The design does not control it.
2. **SendEmail.** The workload calls SESv2 `SendEmail`. It passes the `ARL-ITS` identity ARN as `FromEmailAddressIdentityArn`. SES checks four things:
   - The role's own policy allows `ses:SendEmail` and `ses:SendRawEmail`, and only when `ses:FromAddress` matches the one address the role was built with.
   - The identity policy `AllowApprovedSenderRoles` on `aws.arl.psu.edu` allows it, because the caller is in our organization and its role name matches `ARL-SES-Sender-*`.
   - The SCP `ARL-Deny-SES-Send-Except-Approved` does not deny it (only matters in accounts it is attached to).
   - The recipient is allowed. The sending account is in the SES sandbox, so the recipient must be a verified identity in the sending account (the red box in the diagram).
3. **Deliver.** SES signs the message with DKIM and delivers it. SPF, DKIM, and DMARC pass because of the DNS records in `ARL DNS`.

Replies bounce. `aws.arl.psu.edu` has no MX record. Alerts should leave Reply-To blank and say the address is not monitored.

### 2.3 How a sending account is set up (the "deploys" arrow)

A person with `AdministratorAccess` in `ARL-ITS` creates a StackSet from `aws/govcloud/ses/ses-sender-role-stackset.yaml`, with the sender name and the From address as parameters. They deploy it to the one sending account. CloudFormation creates the role there. Nobody signs in to the sending account.

Why a StackSet and not a hand-built role:

- `ARL-Guardrails-Global` blocks anyone in a member account, including administrators, from attaching permissions to, editing the trust of, or deleting `ARL-*` roles. Hand-building the role from an SSO login is denied. The StackSet's own execution role is the way in.
- The role belongs to the stack. The sending account's administrators cannot loosen it.
- Removing a sender is one action.

One StackSet makes one sender: one name, one From address. A second From address needs a second StackSet.

### 2.4 What stops what

| Layer | Where it lives | What it stops | Live today |
|---|---|---|---|
| Role policy with `ses:FromAddress` lock | Sending account, created by the StackSet | A role sending as any address other than its own | Per deployed role. Tested |
| Identity policy `AllowApprovedSenderRoles` | `aws.arl.psu.edu` in `ARL-ITS` | Anyone outside the organization, and any role not named `ARL-SES-Sender-*` | Yes |
| SCP `ARL-Deny-SES-Send-Except-Approved` (p-iyjam8nn) | `ARLPSU`, attached to accounts | A role not named `ARL-SES-Sender-*` sending through SES from that account at all, such as one using its own SES identity | `ARL-ITS-Sandbox` and `GIDS-Nimbus` |
| SCP `ARL-Guardrails-Global` (p-fk8c2yj2), statement `ProtectRoles` | `ARLPSU`, attached at the organization root | Editing or deleting `ARL-*` roles, so a sender role cannot be loosened from inside its account | Yes, all accounts |

The identity policy and the SCP overlap for the sender role itself. The SCP's extra value is blocking SES sends that never touch our identity, such as an account sending as its own verified address. It is not attached beyond the sandbox yet (Section 6, item 4).

### 2.5 Known design risk: the identity ARN

Sending through another account's identity needs the sender to pass the identity ARN (`FromEmailAddressIdentityArn` in SESv2, `SourceArn` in SESv1). Application code and the SDK can do that. Some AWS services and third-party tools cannot. The fallback is that the team publishes to SNS or EventBridge in its account and one Lambda in `ARL-ITS` sends. We decide per team once we know what they send (Section 6, item 3).

---

## 3. Setting up a sending account

The step-by-step console and CLI procedure is in the admin guide. This is the outline, so you can see how it fits.

1. In `ARL-ITS`, create the StackSet `ARL-SES-Sender-<name>` from `ses-sender-role-stackset.yaml`. Parameters: `SenderName` and `FromAddress` (must end in `@aws.arl.psu.edu`).
2. Deploy it to the sending account: target OU `r-tgcj` (the organization root, because service-managed StackSets always target an OU), account filter **Intersection**, the 12-digit account ID, Region `us-gov-west-1`.
3. Confirm the stack instance shows `CURRENT`.
4. The requester verifies each recipient address in the sending account's SES (sandbox rule).
5. Give the requester the user guide and the role name.
6. Optional: someone with `ARLPSU` access attaches the SCP to the account, only after the role exists.
7. Add an entry to the change log.

To remove a sender, delete the stack instance from the StackSet, delete the StackSet if it is empty, detach the SCP if no sender role remains, and log it.

---

## 4. Status

Status as of 2026-12-22. "Tested" means a real call against AWS with the result recorded in the change log or in Section 8.

| Item | State |
|---|---|
| Domain verification, DKIM, MAIL FROM | Done and `SUCCESS` (2026-11-29) |
| SPF, DKIM, DMARC on a delivered message | Tested, evidence in `aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md` |
| Identity policy | Applied 2026-11-23 |
| SCP `ARL-Deny-SES-Send-Except-Approved` | Created 2026-11-23. Attached to `ARL-ITS-Sandbox` and, since 2026-12-22, `GIDS-Nimbus` |
| `ProtectRoles` bypass through `stacksets-exec-*` | Fixed at the organization root 2026-11-29. Details in `guardrails-stacksets-exec-fix.md` |
| Cross-account send, approved role | Tested from `ARL-ITS-Sandbox` and from `GIDS-Nimbus` |
| Unapproved role denied | Tested. Not known whether the identity policy or the SCP did it |
| `ses:FromAddress` lock | Tested 2026-11-29. A wrong From is denied for `SendEmail` and `SendRawEmail`. A raw message with a different header From was accepted, and the recipient saw the envelope From, so SES replaced the header. Checked in Outlook only |
| Sender-role StackSet, create, update, delete, from `ARLPSU` | Tested in `ARL-ITS-Sandbox` (2026-11-29) and `GIDS-Nimbus` (2026-12-22) |
| Sender-role StackSet from `ARL-ITS` (delegated administrator), CLI | Tested 2026-12-22 in `ARL-ITS-Sandbox`: create, deploy (about 11 seconds to `CURRENT`), send as the role, wrong From denied, SSO administrator edit and delete denied, remove, delete. `update-stack-set` from `ARL-ITS` worked for a template change on `GIDS-Nimbus` (2026-12-22). A parameter change was not run |
| StackSet wizard in the console | **Not walked through yet.** The admin guide steps are written from the CLI test and the console layout |
| Sandbox rule | Every sending account is in the SES sandbox. It can send only to recipients verified in that account, or to `success@simulator.amazonses.com` |
| Production access | Not requested |
| Per-message send log | Built, tested, and dropped 2026-11-30. Does not exist. See decision 7 |
| Bounce and complaint alarms | Not built, same reason |
| CloudTrail record of sends | None. CloudTrail does not log `SendEmail`. It does log who assumed a sender role |
| Sending an attachment | Not tested |
| Drift detection, per-account parameter overrides, a second account on one StackSet | Not tested |
| Teams using it | `GIDS-Nimbus` is onboarded (2026-12-22). StackSet `ARL-SES-Sender-Alerts` in `ARL-ITS` deployed the role `ARL-SES-Sender-Alerts` there, sending as `alerts@aws.arl.psu.edu`. Recipient `jbt8@arl.psu.edu` is verified. A test send was accepted. The Quartermaster alert notifier is built but not deployed. The SCP is attached to Nimbus (2026-12-22): an SSO administrator send is denied, and the role's send is accepted |

---

## 5. Decisions

| # | Date | Decision | Why |
|---|---|---|---|
| 1 | 2026-11 | One domain identity, `aws.arl.psu.edu`, in `ARL-ITS` | One set of DNS records and DKIM keys to own. The survey on 2026-11-23 found no existing SES use in any account (Section 7.5) |
| 2 | 2026-11-23 | Sender roles are named `ARL-SES-Sender-<name>` | One naming pattern that the identity policy, the SCP, and `ProtectRoles` can all match |
| 3 | 2026-11-29 | Each role is locked to one From address with `ses:FromAddress` | The domain identity covers every local part, so without the lock any sender could use any address at the domain |
| 4 | 2026-11-29 | Sender roles come from a service-managed StackSet, not by hand | `ProtectRoles` blocks hand-built `ARL-*` roles from an SSO login, and the StackSet-owned role cannot be edited from the sending account |
| 5 | 2026-12-22 | The StackSet is created and run from `ARL-ITS`, not `ARLPSU` | Fewer people need `ARLPSU` access. The identity and its policy already live in `ARL-ITS`, which is already the delegated StackSets administrator. AWS still stores the StackSet in `ARLPSU` and runs it from there. A delegated administrator can deploy to any account in the organization, and `ARLPSU` cannot restrict it. Only `ARLPSU` can attach an SCP (confirmed 2026-12-22: an attach from `ARL-ITS` was denied) |
| 6 | 2026-11-23 | The SCP lives in AWS Organizations, not Kion | The existing guardrails live there and Kion's SCP page is empty. Export it to `aws/govcloud/scps/` after every change |
| 7 | 2026-11-30 | No per-message send log and no bounce alarms | CloudTrail does not record sends. SES cannot force a sender to name a configuration set, so a log that depends on it would be empty. Options if we ever need one: require every sender to name the set, or route sends through a Lambda. Research in `ses-send-log-options.md` |
| 8 | 2026-11-29 | The sender role policy uses `Resource: "*"` | SES also authorizes the recipient identity in the sending account, so a policy limited to the central identity ARN fails. The identity policy and the SCP limit who may send, and the From lock limits what |
| 9 | 2026-11 | No MX on `aws.arl.psu.edu`, Reply-To blank on alerts | Outbound only. Replies bounce, and the message says so |

---

## 6. Open items

Open items only. Closed ones are listed at the end of the section.

### Before any real team uses it

1. ~~**Run the ARL-ITS StackSet path** end to end.~~ Done 2026-12-22 from the CLI in `ARL-ITS-Sandbox`. Only the console wizard (item 2) remains untested.
2. **Walk the StackSet wizard in the console** and fix the admin guide's screen labels.
3. **Find out what the first teams send and how.** Confirm they can pass the identity ARN. If not, use the SNS and Lambda fallback (Section 2.5). `GIDS-Nimbus` (Quartermaster alerts) is the first candidate.
4. **Decide the SCP rollout.** Today it is attached to `ARL-ITS-Sandbox` and `GIDS-Nimbus`. The survey that justified rolling it out (Section 7.5) covered one 24-hour window. Attaching it at the root would also hit `ARL-ITS` itself, so decide whether the identity account is exempt. Test a send from a non-approved role and from an approved role after each attach.
5. **Production access.** Every sending account is in the sandbox and the recipient check runs in the sending account. Work out how GovCloud production access is requested, and whether it can be done per account at scale.

### Should do

6. **Find out which control denied the unapproved role** on 2026-11-29, the identity policy or the SCP. Needs a send from an account that does not have the SCP.
7. **Decide on a send log and bounce alarms**, or accept that we have neither. See decision 7.
8. **Decide the From addresses.** Does `alerts@aws.arl.psu.edu` replace `aws@arl.psu.edu` as the monitoring sender? It also touches `docs/monitoring-standards.md` and the firewall stack. Untested: SESv1 `SendRawEmail` with no `FromEmailAddress`, display-name text, `Reply-To`, and the raw headers of the two messages whose header From SES replaced.
9. **Tighten DMARC** from `p=none` to `p=quarantine` after reviewing clean reports.
10. **Verify two SES documentation claims** before telling Cybersecurity: that CloudTrail does not record `SendEmail`, and the GovCloud inbound limits.
11. **Org-wide CloudTrail.** The trail is account-level (`IsOrganizationTrail: false`) and its log files are not KMS-encrypted. Confirm with the log archive team that member accounts also deliver to the central bucket.
12. **The management account is not covered by the SCP.** Confirm nobody sends from it.
13. **Why can `ARL-ITS` read the organization's SCPs?** On 2026-11-23 `describe-policy` and `list-targets-for-policy` worked from `ARL-ITS`, and the console showed Edit, Delete, and Attach buttons. No delegation policy exists. Tested 2026-12-22: `attach-policy` from `ARL-ITS` was denied (`AccessDeniedException`), so it cannot attach an SCP. `ARL-ITS` can still read them, and nobody knows why. Detach, edit, and delete were not tested. Find out before Cybersecurity asks who can edit the guardrails.

### Cleanup and housekeeping

14. Decide whether to delete the test identities `aws@arl.psu.edu` and `jbt8@arl.psu.edu` in `ARL-ITS`, and `jbt8@arl.psu.edu` in `ARL-ITS-Sandbox` and `GIDS-Nimbus`.
15. ~~Confirm the retest role `stacksets-exec-test` is gone from `ARL-ITS-Sandbox`.~~ Checked 2026-12-22 with `iam list-roles`: only the normal `stacksets-exec-<hash>` role remains.
16. ~~Fix the StackSet template's `Description`.~~ Done 2026-12-22. New wording approved by John, deployed to `GIDS-Nimbus` with `update-stack-set` from `ARL-ITS`.
17. Tell ITS that IT-217679 can be resolved.
18. Confirm what the Kion cloud rule `ARL-Baseline` deploys and whether it relates to `ARL-Guardrails-Global`. Descriptions are identical.
19. Tell the team that manages workstation certificates that the expired `ARL Root CA` (expired 2023-11-11) is still in the Windows root store on the admin workstation.

### Closed

Survey of other accounts (done 2026-11-23). DNS records and verification (done 2026-11-29). Identity policy (done). Header check of the first test email (done, SPF, DKIM, and DMARC pass). `stacksets-exec-*` bypass of `ProtectRoles` (fixed 2026-11-29). Send log, its StackSets, bucket, and configuration sets (built, dropped, and removed 2026-11-30). Sender role onboarding path (StackSet works, tested from `ARLPSU`).

---

## 7. Reference

### 7.1 Identity sending authorization policy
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

### 7.2 Service control policy
Created 2026-11-23 15:45 UTC in the management account as a separate policy, `ARL-Deny-SES-Send-Except-Approved` (policy ID `p-iyjam8nn`), so it is easy to find, explain, and roll back. The file is `aws/govcloud/ses/scp-deny-ses-send-except-approved.json`, and an export of what AWS stores is in `aws/govcloud/scps/`.

**Current attachment: `ARL-ITS-Sandbox` and `GIDS-Nimbus`.** It is not attached to Root or any other account. Rolling it out further is a separate step (Section 6, item 4).

The condition uses `ArnNotLike` on `aws:PrincipalArn` with the GovCloud partition, matching the identity policy in Section 7.1. An earlier draft used `StringNotLike` on `aws:PrincipalARN` with `arn:*`.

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
- This breaks any existing sender whose role does not match the pattern. The survey (Section 7.5) found no existing senders, so nothing should break, but test on `ARL-ITS-Sandbox` first.
- Create the SCP in AWS Organizations, not Kion. The existing guardrails live there and Kion's SCP page is empty (Section 7.5). Export the new SCP into `aws/govcloud/scps/` in this repo after creating it.
- The org has no OUs, so attach to individual accounts first (the sandbox account), then to Root.

### 7.3 The sender role

The template is `aws/govcloud/ses/ses-sender-role-stackset.yaml`. It creates one IAM role, `ARL-SES-Sender-<SenderName>`, with these properties:

- **Trust:** the sending account's own root, so principals in that account with `sts:AssumeRole` permission can use it.
- **Policy `send-as-from-address`:** `ses:SendEmail` and `ses:SendRawEmail` on `Resource: "*"`, only when `ses:FromAddress` equals the `FromAddress` parameter.
- **Parameters:** `SenderName` (1 to 40 letters, numbers, or hyphens) and `FromAddress` (must end in `@aws.arl.psu.edu`).

How `ProtectRoles` treats these roles. `ARL-Guardrails-Global` denies actions such as `iam:AttachRolePolicy`, `PutRolePolicy`, `UpdateAssumeRolePolicy`, and `DeleteRole` on `ARL-*` roles, with exemptions for `ARL-ITSCloudAdminRole`, `CT-GlobalAdmin`, `cloudtamer-service-role`, `OrganizationAccountAccessRole`, `arl-compliance/*`, and `stacksets-exec-*`. The SSO `AdministratorAccess` role is not exempt. Confirmed 2026-11-23: `PutRolePolicy` on `ARL-SES-Sender-Test` as the SSO administrator was denied by p-fk8c2yj2. `CreateRole` is not in the denied list, so an SSO administrator can probably create an empty `ARL-*` role but cannot give it permissions or delete it (not tested). Do not do that. It leaves an orphan that only an exempt role can clean up.

Two ways to create a role without a StackSet exist and both were tested: the PowerShell scripts in `scripts/aws/` (through `OrganizationAccountAccessRole`), and a Kion STAK for `CT-GlobalAdmin` (`protected-iam-roles-and-deploys.md`). The admin guide covers the scripts. A script-made role is not owned by a stack, so a StackSet deploy of the same name fails with "role already exists" until you remove it.

The StackSet-owned role resists edits from inside the sending account. As the sandbox SSO administrator, `PutRolePolicy`, `AttachRolePolicy`, `UpdateAssumeRolePolicy`, and `DeleteRole` were all denied. Starting a stack update from inside the sending account fails and leaves the stack in `UPDATE_ROLLBACK_FAILED`, with the role unchanged.

### 7.4 DNS records (from the ticket)

| Type | Name | Value |
|---|---|---|
| CNAME | `sdvfq6rvzaxwgfucu47mu3mgo4rhuawh._domainkey.aws.arl.psu.edu` | `sdvfq6rvzaxwgfucu47mu3mgo4rhuawh.dkim.amazonses.com` |
| CNAME | `4suavb7tu2l2qxoq3f2cbtdpxq5j7hdt._domainkey.aws.arl.psu.edu` | `4suavb7tu2l2qxoq3f2cbtdpxq5j7hdt.dkim.amazonses.com` |
| CNAME | `yvjcerj2xosepvjlnj4d6uqjxltslszb._domainkey.aws.arl.psu.edu` | `yvjcerj2xosepvjlnj4d6uqjxltslszb.dkim.amazonses.com` |
| MX | `bounce.aws.arl.psu.edu` | `10 feedback-smtp.us-gov-west-1.amazonses.com` |
| TXT | `bounce.aws.arl.psu.edu` | `"v=spf1 include:amazonses.com ~all"` |
| TXT | `_dmarc.aws.arl.psu.edu` | `"v=DMARC1; p=none;"` |

The MX record points at the SES bounce-feedback endpoint for the MAIL FROM subdomain. It does not accept inbound mail, and there is no MX on `aws.arl.psu.edu` itself.

### 7.5 What we found about the organization

Captured 2026-11-22 around 22:51 UTC (`arl-its-govcloud`) and 2026-11-23 around 13:33 UTC (`arlpsu-govcloud`).

| Item | Finding |
|---|---|
| Profile for Shared Services | `arl-its-govcloud` maps to `ARL-ITS`, role `AdministratorAccess` |
| `ARL-ITS` account type | Member account (not the management account) |
| Management profile | `arlpsu-govcloud`, confirmed to be the management account |
| Accounts in org | 20, all active, no OUs |
| SCPs | `FullAWSAccess`, `ARL-Guardrails-Global` (attached at Root), `ARL-Guardrails-DenyIGW` |
| `ARL-Guardrails-Global` | Protects logging, monitoring, roles, account settings, and RAM sharing. **Contains no SES statements** |
| Domain identity `aws.arl.psu.edu` | Exists. Was `FAILED` for verification, DKIM, and MAIL FROM because the DNS records did not exist. **Verification, DKIM, and MAIL FROM are all `SUCCESS` as of 2026-11-29** after ITS created the records and the checks were retried (see the change log) |
| DKIM tokens on the identity | Match the three CNAMEs in the DNS ticket, so the ticket can be fulfilled as submitted |
| Identity sending policy | None at first (`Policies: {}`). **Applied 2026-11-23 15:23 UTC**, see the change log |
| SES account | Sandbox (production access not enabled). Quota 200 per 24 hours, 1 per second |
| Other identities | `aws@arl.psu.edu` and `jbt8@arl.psu.edu` (verified, likely test leftovers) |
| Configuration set | None. The send log's `arl-ses-send-log` and the console-default `my-first-configuration-set` were both removed 2026-11-30 (Section 5, decision 7). The identity has no default set |
| Inbound receiving | `DescribeActiveReceiptRuleSet` returned `InvalidAction` in `us-gov-west-1` |
| CloudTrail | `arl-compliance-BaselineCloudTrail`: multi-region, logging, log file validation on, management events (read and write) on, delivering to central log archive bucket, no delivery errors |

#### Org-wide SES survey

Run 2026-11-23 (13:51 UTC for `us-gov-west-1`, 14:11 UTC for `us-gov-east-1`) using one SSO profile per account (`<account-name>-govcloud`, all sharing the `arlpsu-govcloud` SSO session). Commands: `sesv2 list-email-identities` and `sesv2 get-account`, read-only.

| Result | `us-gov-west-1` | `us-gov-east-1` |
|---|---|---|
| Accounts reachable | 19 of 19 (excluding `ARL-ITS`, surveyed separately) | 20 of 20 |
| Accounts with any SES identity | 0 | 0 |
| Accounts with production access | 0 | 0 |
| Messages sent in last 24 hours | 0 | 0 |

`ARL-ITS` is the only account with SES configured in `us-gov-west-1` (above). It has none in `us-gov-east-1`.

Conclusion: nobody in the org can send through SES today, so the SCP in Section 7.2 will not break an existing sender. This does not prove nobody has ever sent, only that nothing is configured and nothing sent in the last 24 hours.

#### How the org is built (discovered 2026-11-23)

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

## 8. Security evidence for Cybersecurity

Cybersecurity asked for time-stamped proof of three items. The tests were run on the dates shown in each row. Section 4 has the current state.

### 8.1 Only approved services and roles can send

| Layer | Status | Evidence to capture |
|---|---|---|
| Identity policy | **Applied** 2026-11-23 15:23 UTC, verified by read-back at 15:23:14 UTC | Re-capture `aws sesv2 get-email-identity --email-identity aws.arl.psu.edu` showing the policy, plus the console Authorization tab, with a fresh timestamp for Damian. CloudTrail recorded `CreateEmailIdentityPolicy` by `jh.jbt8@arl.psu.edu` at 2026-11-23 15:23:14 UTC |
| SCP | **Created 2026-11-23 15:45 UTC, attached to `ARL-ITS-Sandbox`. Also attached to `GIDS-Nimbus` on 2026-12-22.** Not yet enforced org-wide. CloudTrail recorded `CreatePolicy` (15:45:37 UTC) and `AttachPolicy` (15:45:39 UTC) by `jh.jbt8@arl.psu.edu`. Deny test passed (see Negative test) | Organizations console view of the SCP and its targets, plus `list-targets-for-policy`. Re-capture after it is attached more widely |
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
| MX record explanation | Written | Section 7.4 |
| No MX on `aws.arl.psu.edu` | To confirm | `nslookup -type=MX aws.arl.psu.edu` after DNS is in place |

### 8.3 Logging and monitoring

| Item | Status | Evidence |
|---|---|---|
| CloudTrail enabled | **Done** | Trail `arl-compliance-BaselineCloudTrail`: multi-region, `IsLogging: true`, log file validation on, management events (All), delivered 2026-11-22 17:49 EST with no error |
| Org-wide trail | Not an org trail | The trail is account-level (`IsOrganizationTrail: false`). Confirm with the log archive team that member accounts also deliver to the central bucket |
| SES send activity | **Not available** | No per-message record. The log built on 2026-11-29 was dropped 2026-11-30 because IAM cannot require the configuration set (Section 5, decision 7). CloudTrail shows who assumed a sender role. Bounce and complaint alarms are not built |
| Scope of CloudTrail for SES | Caveat | CloudTrail covers management and API activity (identity and policy changes). Per-message send monitoring comes from SES event publishing. Verify this wording against the SES documentation before sending to Damian |

### 8.4 Proof-capture checklist

For each capture, include a timestamp. In PowerShell run `Get-Date -Format o` before the command, and include it in the screenshot.

- [ ] Identity policy (CLI output and console)
- [ ] SCP content and targets (Organizations console)
- [x] Negative and positive send tests (sandbox 2026-11-23, cross-account 2026-11-29). CloudTrail lookup on 2026-11-29 found no `SendEmail` events in ARL-ITS or ARL-ITS-Sandbox (see the change log)
- [ ] Receipt rule set check
- [ ] Trail status and event selectors
- [ ] ~~Configuration set event destination~~ Dropped with the send log (Section 5, decision 7)
- [ ] CloudWatch alarms on bounce and complaint rates
- [x] DNS verification (`SUCCESS` for verification, DKIM, and MAIL FROM, confirmed 2026-11-29)

---

## 9. Discovery commands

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

