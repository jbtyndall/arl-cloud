# Shared Email Sending: Admin Guide

Last updated: 2026-11-29

For the SysAdmin team and the Cloud Architect. Users read `../user-guide/shared-email-sending.md`. Design decisions and security evidence are in `../../govcloud/docs/centralized-ses-email-sending.md`.

## 1. Overview

Shared Email Sending lets any ARL GovCloud account send email as `<anything>@aws.arl.psu.edu` through one SES domain identity, without each account verifying its own domain or managing DKIM and DNS.

- The domain identity `aws.arl.psu.edu` lives in ARL-ITS (890884507059, us-gov-west-1).
- A sending account gets an IAM role named `ARL-SES-Sender-<name>`. Only roles with that name pattern in our organization (`o-uwpj5760j5`) are allowed by the identity policy.
- The role is locked to one From address with the `ses:FromAddress` condition.
- The `ARL-Deny-SES-Send-Except-Approved` SCP (p-iyjam8nn) denies SES sending from anything else. It is attached to ARL-ITS-Sandbox only.
- Mail is signed with DKIM for `aws.arl.psu.edu`. SPF and DMARC pass. DMARC policy is `p=none`.
- `aws.arl.psu.edu` has no MX record, so replies bounce. Alerts should leave Reply-To blank and say the address is unmonitored.

![Shared Email Sending architecture](images/shared-email-sending-architecture.png)

The PNG has the editable diagram embedded. Edit `shared-email-sending-architecture.drawio` (or open the PNG in draw.io), then re-export. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-architecture.png shared-email-sending-architecture.drawio
```

## 2. Status and what is tested

| Item | Status |
|---|---|
| Domain verification, DKIM, MAIL FROM | Done, `SUCCESS` (2026-11-29) |
| SPF, DKIM, DMARC on a delivered message | Tested. Evidence: `aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md` |
| Cross-account send, approved role | Tested from ARL-ITS-Sandbox |
| Unapproved role denied | Tested. Not known whether the identity policy or the SCP did it |
| `ses:FromAddress` lock | Tested with `SendEmail` only. Not tested with `SendRawEmail` or when header and envelope From differ |
| Production access (out of sandbox) | Not requested. Every sending account is in the SES sandbox |
| Onboarding and back-out scripts | Run live in ARL-ITS-Sandbox on 2026-11-29: role create, recipient create, send as the new role (allowed) and from another address (denied), back-out of the role and a pending recipient, and a rerun that skipped cleanly. `-DetachScp` was only run with `-WhatIf`. Not tested on any other account |
| StackSet onboarding | Template written and passes `validate-template` (`aws/govcloud/ses/ses-sender-role-stackset.yaml`). Never deployed. The scripts below are the current path |
| `stacksets-exec-*` bypass of `ProtectRoles` | Closed at Root on 2026-11-29 (`aws/govcloud/docs/guardrails-stacksets-exec-fix.md`). Before that, any account admin could get around the role protection |
| Event destination, alarms, CloudTrail confirmation of sends | Not built |
| Attached SCP scope | ARL-ITS-Sandbox only |

Until production access is sorted out, a sending account can only send to recipients verified in that account, or to `success@simulator.amazonses.com`.

## 3. Operations

All write steps below change AWS. Log each one at INFO with old -> new in the change log (design doc Section 10). The scripts do this for you in their console output.

Sign in first: `! aws sso login --profile arlpsu-govcloud`

### 3.1 Onboard a sending account

You need the account ID, a short name for the role, and the one From address.

**Manual steps**

1. In the AWS access portal, sign in to `arlpsu-govcloud` (117021256943).
2. Switch role to `OrganizationAccountAccessRole` in the sending account. SSO admin roles in the sending account cannot do this step because `ProtectRoles` blocks changes to `ARL-*` roles.
3. IAM > Roles > Create role > Custom trust policy. Paste:

   ```json
   {"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":"arn:aws-us-gov:iam::<ACCOUNT_ID>:root"},"Action":"sts:AssumeRole"}]}
   ```
4. Skip managed policies. Name the role `ARL-SES-Sender-<name>`. Create it.
5. Open the role > Add permissions > Create inline policy > JSON. Name it `send-as-<local-part>`. Paste:

   ```json
   {"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["ses:SendEmail","ses:SendRawEmail"],"Resource":"*","Condition":{"StringEquals":{"ses:FromAddress":"<local-part>@aws.arl.psu.edu"}}}]}
   ```

   `Resource` must stay `*`. SES also authorizes the recipient identity in the sending account, so a policy limited to the central identity ARN fails.
6. Tell the requester how to send (user guide) and that they must verify recipients (Section 3.3).

**Script** (PowerShell 7, from the repo root). Preview first:

```powershell
./scripts/aws/Add-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -FromAddress alerts@aws.arl.psu.edu -WhatIf
```

Then run it without `-WhatIf` and answer the confirmation prompt:

```powershell
./scripts/aws/Add-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -FromAddress alerts@aws.arl.psu.edu
```

The script assumes `OrganizationAccountAccessRole` from `arlpsu-govcloud`, creates the role and policy, and restores your credentials. It refuses to overwrite an existing role. It was run live in ARL-ITS-Sandbox (design doc Section 10).

### 3.2 Attach or detach the SCP

Only attach the SCP to an account that has an `ARL-SES-Sender-*` role, or its workloads lose SES. Test in a sandbox account first.

**Manual:** AWS Organizations > Policies > Service control policies > `ARL-Deny-SES-Send-Except-Approved` > Targets > Attach (or Detach).

**CLI:**

```powershell
aws organizations attach-policy --policy-id p-iyjam8nn --target-id 882729674333 --profile arlpsu-govcloud
aws organizations detach-policy --policy-id p-iyjam8nn --target-id 882729674333 --profile arlpsu-govcloud
aws organizations list-policies-for-target --target-id 882729674333 --filter SERVICE_CONTROL_POLICY --profile arlpsu-govcloud
```

Run the lines one at a time. After attaching, re-export the SCP if you changed it (`aws/README.md`).

### 3.3 Verify a recipient (sandbox)

Done in the sending account, not ARL-ITS. The requester or an admin with SES access there does it.

**Manual:** SES > Identities > Create identity > Email address > enter the recipient > Create. The recipient clicks the emailed link.

**CLI:**

```powershell
aws sesv2 create-email-identity --email-identity jbt8@arl.psu.edu --profile arl-its-sandbox-govcloud --region us-gov-west-1
aws sesv2 get-email-identity --email-identity jbt8@arl.psu.edu --profile arl-its-sandbox-govcloud --region us-gov-west-1 --query VerifiedForSendingStatus
```

The status is `false` until the link is clicked. This is a write, so log it at INFO.

### 3.4 Check status

Read-only. Domain health:

```powershell
aws sesv2 get-email-identity --email-identity aws.arl.psu.edu --profile arl-its-govcloud --region us-gov-west-1 --query "{Verified:VerifiedForSendingStatus,Dkim:DkimAttributes.Status,MailFrom:MailFromAttributes.MailFromDomainStatus}"
```

Expect `true`, `SUCCESS`, `SUCCESS`. Does an account have a sender role:

```powershell
aws iam list-roles --query "Roles[?starts_with(RoleName,'ARL-SES-Sender-')].RoleName" --profile arl-its-sandbox-govcloud
```

Where is the SCP attached:

```powershell
aws organizations list-targets-for-policy --policy-id p-iyjam8nn --profile arlpsu-govcloud
```

### 3.5 Back out everything for an account

Use this to undo onboarding in one pass: the sender role(s), the recipient identities, and optionally the SCP attachment. It asks once, skips anything already gone, and is safe to rerun. It does not touch the central identity in ARL-ITS.

```powershell
./scripts/aws/Undo-SesOnboarding.ps1 -AccountId 882729674333 -SenderName Alerts -RecipientAddress jbt8@arl.psu.edu -DetachScp -WhatIf
./scripts/aws/Undo-SesOnboarding.ps1 -AccountId 882729674333 -SenderName Alerts -RecipientAddress jbt8@arl.psu.edu -DetachScp
```

Run the lines one at a time. Leave off `-DetachScp` to keep the SCP. Deleting a verified recipient means they must verify again later.

To add or remove a single recipient: `Add-SesRecipient.ps1` and `Remove-SesRecipient.ps1` (same `-AccountId` and `-RecipientAddress` parameters). The manual equivalents are in Section 3.3 and the SES console (Identities > select > Delete).

### 3.6 Offboard just the role

**Manual:** repeat 3.1 steps 1 and 2, then IAM > Roles > `ARL-SES-Sender-<name>` > delete the inline policy, then delete the role. Detach the SCP if no other sender role remains in that account (3.2).

**Script:**

```powershell
./scripts/aws/Remove-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -WhatIf
./scripts/aws/Remove-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts
```

Run the lines one at a time. Recipient identities that the team verified in its own SES stay. Remove them only if the team asks.

## 4. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `AccessDeniedException` naming `identity/<recipient>` in the sending account | Either the role policy `Resource` is limited to the central identity ARN, or the From address does not match `ses:FromAddress`. The error text is the same for both | Confirm `Resource` is `*`, then confirm the From address matches the lock |
| `AccessDeniedException` from a role not named `ARL-SES-Sender-*` | Working as designed | Use an approved role |
| `MessageRejected: Email address is not verified` | Sending account is in the sandbox and the recipient is not verified there | Section 3.3, or request production access |
| Send fails from another account with no identity found | Cross-account sends need the identity ARN | Pass `arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu` |
| Cannot create or edit the role as an SSO admin | `ProtectRoles` in `ARL-Guardrails-Global` | Use `OrganizationAccountAccessRole` (the scripts do) |
| Script says the sign-in is missing or expired | SSO token expired | `aws sso login --profile arlpsu-govcloud` |
| Recipient sees `[External]` in the subject | Mail flow tag added by ARL mail | Expected, nothing to fix |
| Replies bounce | No MX on `aws.arl.psu.edu` | Expected. Leave Reply-To blank |

## 5. Known gaps

See design doc Section 9 for the full list. The ones that matter to operators: production access per account, `ses:FromAddress` with `SendRawEmail`, CloudTrail confirmation of `SendEmail`, and the StackSet onboarding path.
