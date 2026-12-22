# Shared Email Sending: Admin Guide

Last updated: 2026-12-22 (StackSets run from ARL-ITS)

This guide is for the SysAdmin team and the Cloud Architect. Users read `../user-guide/shared-email-sending.md`. Design decisions and security evidence are in `../../govcloud/docs/centralized-ses-email-sending.md`.

## Send email from any ARL GovCloud account with one shared domain

Applications in our AWS accounts need to send email: alerts, job notifications, reports. Amazon Simple Email Service (SES) does the sending, but it wants a verified domain, DKIM keys, and DNS records. Doing that in every account would mean dozens of copies of the same setup, and nobody would own them.

Instead, we set up the domain once. The domain `aws.arl.psu.edu` lives in a single account, ARL-ITS. Any other account can send as an address at that domain, such as `alerts@aws.arl.psu.edu`, by using a role that we create for it. You never touch DNS or DKIM when you add a sender.

In this guide, you will:

- Learn how a message gets from an application to a mailbox, and what protects the setup.
- Learn where each piece lives, so you know which account you are working in.
- Add a sending account by deploying a CloudFormation StackSet, using the AWS Management Console.
- Remove a sending account.
- Find the same steps for the AWS CLI in the Advanced section.

You do not need to write code. You do need to be comfortable signing in to AWS and following console steps. The next section covers the AWS terms you will see.

## Terms you will see

| Term | What it means here |
|---|---|
| **Account** | A container for AWS resources, with its own users, roles, and bill. We have one per project or team. |
| **Organization** | The group that holds all of ARL's GovCloud accounts. One account, `arlpsu-govcloud`, manages it. |
| **SCP (service control policy)** | A rule set on the organization that limits what any account can do, even its administrators. |
| **IAM role** | An identity that an application or person temporarily assumes to get permissions. |
| **SES identity** | An email address or domain that SES is allowed to send as. Ours is `aws.arl.psu.edu`. |
| **CloudFormation stack** | A set of AWS resources created from one template file and managed as a unit. |
| **StackSet** | A CloudFormation feature that deploys one template as a stack into other accounts from a central account. |
| **Stack instance** | The stack a StackSet creates in one account. |
| **Delegated administrator** | A member account the organization allows to manage StackSets for the other accounts. Ours is `ARL-ITS`. |
| **SES sandbox** | The default SES limit. A sandbox account can send only to addresses verified in that account. |

## Solution overview

### How a message gets sent

![Shared Email Sending architecture](images/shared-email-sending-architecture.png)

1. A workload in the sending account assumes the role `ARL-SES-Sender-<name>`.
2. The workload calls SES `SendEmail` with the ARL-ITS domain identity as the sender identity.
3. The identity policy `AllowApprovedSenderRoles` checks the caller. Only roles named `ARL-SES-Sender-*` in our organization are allowed.
4. SES signs the message with DKIM and delivers it. SPF, DKIM, and DMARC pass.

There is no per-message send log. See [Who sent a message](#who-sent-a-message).

Three things limit what a sender can do:

- **The role is locked to one From address.** The role's policy uses the `ses:FromAddress` condition, so a send with any other From address is denied.
- **The SCP `ARL-Deny-SES-Send-Except-Approved`** (p-iyjam8nn) blocks SES sending from any other role in the account. It is attached to ARL-ITS-Sandbox and GIDS-Nimbus.
- **The SCP `ARL-Guardrails-Global`** (p-fk8c2yj2, attached at the organization root) stops account administrators from editing or deleting `ARL-*` roles. A sender role cannot be loosened by someone in the sending account.

The domain has no MX record, so replies bounce. Alerts should leave Reply-To blank and say the address is not monitored. DMARC policy is `p=none`.

### How a sending account gets set up

![Shared Email Sending deployment](images/shared-email-sending-deployment.png)

You create and deploy the StackSet in `ARL-ITS`, the delegated StackSets administrator. The one exception is attaching the optional SCP, which only the `arlpsu-govcloud` management account can do. You never sign in to the sending account.

1. You create a StackSet in ARL-ITS from the template `aws/govcloud/ses/ses-sender-role-stackset.yaml`. The StackSet holds the sender name and the From address.
2. You deploy the StackSet to the sending account. CloudFormation creates a stack instance there.
3. The stack instance creates the role `ARL-SES-Sender-<name>`.

You will also see a role named `stacksets-exec-<hash>` appear in the sending account. CloudFormation creates it and uses it to build the stack. Leave it alone. It comes back every time you deploy.

Why a StackSet instead of creating the role by hand:

- One template file defines the role, so every sender looks the same.
- You deploy from one account. There is no switching into a privileged role in each sending account.
- Removing a sender is one action, and it cleans up after itself.
- The role belongs to the stack. We tested editing it from inside the sending account as an administrator, and every IAM change was denied.

One StackSet makes one sender: one name and one From address. Another From address means another StackSet. You can deploy the same StackSet to more than one account, but those accounts then share the same From address.

## Prerequisites

- Access to `ARL-ITS` (890884507059) with AdministratorAccess, through the AWS access portal. This is where you create and deploy StackSets.
- Access to `arlpsu-govcloud` (117021256943) only if you attach the SCP (Step 6).
- The 12-digit account ID of the sending account.
- A short name for the role, using letters, numbers, and hyphens (up to 40 characters). The role becomes `ARL-SES-Sender-<name>`.
- The one From address the role may use, at `aws.arl.psu.edu`, for example `alerts@aws.arl.psu.edu`.
- A copy of `aws/govcloud/ses/ses-sender-role-stackset.yaml` from this repository on the machine where you run the browser.

Check that the sending account is in the organization and is not suspended. A StackSet can only deploy to active accounts in the organization.

## Walkthrough: add a sending account

### Step 1: Create the StackSet

You do this once per sender. If the StackSet already exists, go to Step 2.

1. Sign in to the AWS access portal and open the `ARL-ITS` account.
2. Set the Region selector to **US-West (us-gov-west-1)**.
3. Open **CloudFormation** and choose **StackSets** in the left menu.
4. Choose **Create StackSet**.
5. Under **Permissions**, choose **Service-managed permissions**.
6. Under **Prerequisite - Prepare template**, choose **Template is ready**. Under **Specify template**, choose **Upload a template file** and upload `ses-sender-role-stackset.yaml`. Choose **Next**.
7. Enter a StackSet name: `ARL-SES-Sender-<name>`. For example, `ARL-SES-Sender-Alerts`.
8. Fill in the two parameters:
   - **SenderName**: the short name, for example `Alerts`.
   - **FromAddress**: the From address, for example `alerts@aws.arl.psu.edu`. The template rejects any address outside `aws.arl.psu.edu`.
9. Choose **Next**.
10. On the **Configure StackSet options** page, under **Execution configuration**, choose **Active**.
11. Under **Capabilities**, check the box that says CloudFormation might create IAM resources. The template creates a named IAM role, so this is required.
12. Choose **Next**.
13. On the **Set deployment options** page, under **Automatic deployment**, choose **Deactivated**. We add accounts one at a time on purpose.
14. This page also asks for **Deployment targets**. Enter the same targets as Step 2 (OU `r-tgcj`, account filter **Intersection**, the sending account's ID, Region **US GovCloud (US-West)**). That deploys the first account as part of creating the StackSet, and Step 2 is then already done. Leave the targets for Step 2 if the wizard lets you continue without them.
15. Choose **Next**, review, and choose **Submit** (some console versions label it **Create StackSet**).

You sign in to `ARL-ITS` for all of this. The console has no separate "delegated administrator" option in this wizard. AWS stores the StackSet in the management account and runs its operations from there, so the StackSet is also visible from `arlpsu-govcloud`.

Steps 10 and 13 to 15 come from the AWS documentation for service-managed StackSets. They have not been walked through in the console yet.

### Step 2: Deploy it to the sending account

1. Open the StackSet `ARL-SES-Sender-<name>`.
2. Choose **Actions**, then **Add new stacks to StackSet**.
3. Under **Deployment targets**, choose **Deploy to organizational units (OUs)**.
4. In **Organizational unit ID**, enter `r-tgcj`. This is the organization root. It looks odd, but service-managed StackSets always target an OU. The account list in the next step narrows it to one account.
5. Set **Account filter** to **Intersection**, and enter the sending account's 12-digit ID in the account numbers box. Intersection means "only this account, if it falls under the OU."
6. Under **Specify regions**, choose **US GovCloud (US-West)**.
7. Choose **Next**, review, and **Submit**.

Check the account ID twice. A wrong ID deploys a role into the wrong account.

### Step 3: Confirm it worked

1. Open the StackSet and choose the **Stack instances** tab.
2. Wait for the instance to show **CURRENT**. Refresh the page every so often.
3. If it shows **FAILED** or **OUTDATED**, open the instance and read the status reason. See Troubleshooting.

When it shows CURRENT, the role `ARL-SES-Sender-<name>` exists in the sending account.

### Step 4: Have the requester verify recipients

Every new sending account is in the SES sandbox. It can only send to addresses verified in that account. The requester does this in the sending account:

1. Open **Amazon SES** in the `us-gov-west-1` Region.
2. Choose **Identities**, then **Create identity**, then **Email address**.
3. Enter the recipient's address and create it.
4. The recipient clicks the link in the email AWS sends. The identity status changes to **Verified**.

To test without a real mailbox, send to `success@simulator.amazonses.com`.

### Step 5: Hand off to the requester

Send the requester the user guide (`../user-guide/shared-email-sending.md`) and tell them the role name. If you want to test the send yourself, the CLI command is in the Advanced section.

### Step 6: Attach the SCP (optional)

Only the `arlpsu-govcloud` management account can attach an SCP. `ARL-ITS` cannot. An attach from `ARL-ITS` was denied on 2026-12-22 (`AccessDeniedException`).

Attach `ARL-Deny-SES-Send-Except-Approved` only after the sender role exists. If you attach it first, the account's workloads lose SES. Test in a sandbox account before any real one.

1. Sign in to `arlpsu-govcloud` and open **AWS Organizations**.
2. Choose **Policies**, then **Service control policies**, then `ARL-Deny-SES-Send-Except-Approved`.
3. On the **Targets** tab, choose **Attach**, pick the sending account, and attach.

### Step 7: Log the change

Every write above changes AWS. Add an entry to the change log (`../../govcloud/docs/centralized-ses-email-sending-change-log.md`) in the same format as the existing entries. Include the account, the StackSet name, the From address, and the date.

## Operations

### Change the From address or the sender name

Edit the StackSet, not the stack in the sending account.

1. Open the StackSet and choose **Actions**, then **Edit StackSet details**.
2. Change the parameter, then step through the wizard and submit.

CloudFormation updates every instance. Changing `SenderName` renames the role, which breaks any application using the old name, so warn the requester first.

### Check status

- **A sender is deployed:** StackSets > the StackSet > **Stack instances**. Look for **CURRENT**.
- **Domain health:** sign in to `ARL-ITS` (890884507059), open SES in `us-gov-west-1`, then **Identities** > `aws.arl.psu.edu`. Expect Verified, DKIM **Successful**, and MAIL FROM **Successful**.
- **Where the SCP is attached:** Organizations > Policies > Service control policies > `ARL-Deny-SES-Send-Except-Approved` > **Targets**.

### Remove a sending account

1. Sign in to `ARL-ITS`, Region US-West, and open the StackSet.
2. Choose **Actions**, then **Delete stacks from StackSet**.
3. Use the same targets as the deploy: **Deploy to organizational units**, OU `r-tgcj`, account filter **Intersection**, the account ID, Region **US GovCloud (US-West)**. Leave **Retain stacks** unchecked.
4. Wait for the instance to disappear from the **Stack instances** tab.
5. If no accounts remain in the StackSet, choose **Actions**, then **Delete StackSet**.
6. If the account had the SCP attached and no other sender role remains, detach it (Organizations > the SCP > **Targets**).
7. Log the change (Step 7 above).

Recipient identities the team verified in its own SES stay. Remove them only if the team asks.

### Who sent a message

There is no per-message log. CloudTrail does not record `SendEmail` or `SendRawEmail`, and SES has no way to force every sender through a logging mechanism. What you have is the role name, the From address, and who assumed the role.

If you know the sending account and roughly when the message went out:

1. The From address tells you the role. Each From address belongs to one `ARL-SES-Sender-<name>` role (one StackSet).
2. Sign in to the sending account, open **CloudTrail**, then **Event history**. Set **Lookup attributes** to **Event name** = `AssumeRole`, and set the time range around the send.
3. Find the event where the role in **Resources** matches the role name. **User name** or the event's `userIdentity` is the person or the service that assumed it.

Limits:

- The role's credentials last up to the session duration, and an application can reuse them, so the `AssumeRole` can be hours before the send. Widen the time range.
- If an application assumed the role, the user is a service role, not a person. Ask the owner of the account.
- Event history goes back 90 days.
- This shows who could have sent, not which message they sent. You cannot list what a role sent, and you cannot see recipients or subjects from AWS.

The recipient's mailbox is the other source. Message headers carry the message ID and the sending time. The test headers are in `aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md`.

### A per-message log

We built one and dropped it on 2026-11-30. It logged only senders who named a configuration set, and nothing can force that. Getting a log that covers every message means either requiring every sender to name the set, or routing sends through a Lambda function. The research, the working build, the diagram, and both options are in `../../govcloud/docs/ses-send-log-options.md`. Read it before anyone asks for audit logging of sends.

### Do not edit the stack in the sending account

CloudFormation lets you start an update on a StackSet-owned stack from inside the sending account. It fails, and the stack ends up in `UPDATE_ROLLBACK_FAILED` while the StackSet still looks healthy. The role is not changed. If this happens, delete the stack instance from `ARL-ITS` (see Remove a sending account), and deploy it again.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Stack instance is **FAILED** and the reason mentions the role already exists | A role named `ARL-SES-Sender-<name>` already exists in the account, for example from an earlier manual setup | Remove the old role (see Advanced, scripts), then deploy again |
| Stack instance is **FAILED** and the reason mentions permissions | The `stacksets-exec-*` role is missing or blocked, or the account is not in the organization | Check the account ID and that the account is active. If it persists, open a ticket with the status reason |
| Stack instance is stuck in **OUTDATED** after you edit the StackSet | The update did not reach that account | Open the instance for the reason. Retry from the StackSet |
| Create StackSet says the template is invalid | The `FromAddress` is not at `aws.arl.psu.edu`, or the name has characters other than letters, numbers, and hyphens | Fix the parameter |
| `AccessDeniedException` naming `identity/<recipient>` in the sending account | Either the role policy `Resource` is limited to the central identity ARN, or the From address does not match `ses:FromAddress`. The error text is the same for both | The template sets `Resource` to `*`. Confirm the From address matches the lock |
| `AccessDeniedException` from a role not named `ARL-SES-Sender-*` | Working as designed | Use the approved role |
| `MessageRejected: Email address is not verified` | The account is in the SES sandbox and the recipient is not verified there | Step 4, or request production access |
| Send fails with no identity found | Cross-account sends need the identity ARN | Pass `arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu` |
| Cannot edit or delete the role as an SSO admin | `ARL-Guardrails-Global` blocks it, by design | Change the StackSet instead |
| Recipient sees `[External]` in the subject | Mail flow tag added by ARL mail | Expected |
| Replies bounce | No MX on `aws.arl.psu.edu` | Expected. Leave Reply-To blank |

## Advanced: the AWS CLI

Everything above can be done from a terminal. These commands were run against GovCloud on 2026-11-29. Run them one at a time.

First sign in: `! aws sso login --profile arlpsu-govcloud`. One GovCloud login covers every account. The commands below are for Git Bash from the repository root. Always pass `--profile`, because the default profile has no credentials. StackSet commands use the `arl-its-govcloud` profile with `--call-as DELEGATED_ADMIN`. The SCP commands use `arlpsu-govcloud`.

The create, deploy, check, and remove StackSet commands below were run from `arl-its-govcloud` on 2026-12-22 and worked. `update-stack-set` also worked from there for a template change. Changing a parameter was not run from there.

### Create the StackSet and deploy to an account

```
aws cloudformation create-stack-set --stack-set-name ARL-SES-Sender-Alerts --template-body file://aws/govcloud/ses/ses-sender-role-stackset.yaml --parameters ParameterKey=SenderName,ParameterValue=Alerts ParameterKey=FromAddress,ParameterValue=alerts@aws.arl.psu.edu --capabilities CAPABILITY_NAMED_IAM --permission-model SERVICE_MANAGED --auto-deployment Enabled=false --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
aws cloudformation create-stack-instances --stack-set-name ARL-SES-Sender-Alerts --deployment-targets OrganizationalUnitIds=r-tgcj,Accounts=<ACCOUNT_ID>,AccountFilterType=INTERSECTION --regions us-gov-west-1 --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
```

`r-tgcj` is the organization root. `AccountFilterType=INTERSECTION` limits the deployment to the account you list.

### Check progress

```
aws cloudformation list-stack-instances --stack-set-name ARL-SES-Sender-Alerts --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
```

Look for `"Status": "CURRENT"`.

### Remove an account and the StackSet

```
aws cloudformation delete-stack-instances --stack-set-name ARL-SES-Sender-Alerts --deployment-targets OrganizationalUnitIds=r-tgcj,Accounts=<ACCOUNT_ID>,AccountFilterType=INTERSECTION --regions us-gov-west-1 --no-retain-stacks --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
aws cloudformation delete-stack-set --stack-set-name ARL-SES-Sender-Alerts --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
```

### Attach or detach the SCP

Run these as a user who can write in `arlpsu-govcloud`. The SSO profile `arlpsu-govcloud` works for reads. Cloud Architect only: on 2026-12-22 the attach to GIDS-Nimbus ran as `CT-GlobalAdmin` in `arlpsu-govcloud`, with a temporary key from the Kion API (`kion/docs/kion-api.md`), and the key stayed in environment variables.

After an attach or detach, re-export the target list to `aws/govcloud/scps/ARL-Deny-SES-Send-Except-Approved.targets.json`, and check it with a send. An SSO administrator send in the account must fail. A send as the sender role must work.

```
aws organizations attach-policy --policy-id p-iyjam8nn --target-id <ACCOUNT_ID> --profile arlpsu-govcloud --region us-gov-west-1
aws organizations detach-policy --policy-id p-iyjam8nn --target-id <ACCOUNT_ID> --profile arlpsu-govcloud --region us-gov-west-1
aws organizations list-targets-for-policy --policy-id p-iyjam8nn --profile arlpsu-govcloud --region us-gov-west-1
```

Re-export the SCP to `aws/govcloud/scps/` if you changed its content.

### Check domain health

```
aws sesv2 get-email-identity --email-identity aws.arl.psu.edu --profile arl-its-govcloud --region us-gov-west-1 --query "{Verified:VerifiedForSendingStatus,Dkim:DkimAttributes.Status,MailFrom:MailFromAttributes.MailFromDomainStatus}"
```

Expect `true`, `SUCCESS`, `SUCCESS`.

### Verify a recipient

Run this against the sending account's profile. It is a write, so log it.

```
aws sesv2 create-email-identity --email-identity jbt8@arl.psu.edu --profile arl-its-sandbox-govcloud --region us-gov-west-1
aws sesv2 get-email-identity --email-identity jbt8@arl.psu.edu --profile arl-its-sandbox-govcloud --region us-gov-west-1 --query VerifiedForSendingStatus
```

The status is `false` until the recipient clicks the link.

### Test a send

Assume the sender role in the sending account, then send. The command is in the user guide (`../user-guide/shared-email-sending.md`, "Send an email"). Run it with the role's credentials.

### Change a StackSet's parameters

```
aws cloudformation update-stack-set --stack-set-name ARL-SES-Sender-Alerts --use-previous-template --parameters ParameterKey=SenderName,UsePreviousValue=true ParameterKey=FromAddress,ParameterValue=alerts2@aws.arl.psu.edu --capabilities CAPABILITY_NAMED_IAM --call-as DELEGATED_ADMIN --profile arl-its-govcloud --region us-gov-west-1
```

This command was not run in testing. The update was tested only through the SSM parameter test StackSet, not this template.

### Scripts that skip the StackSet

Five PowerShell 7 scripts in `scripts/aws/` create and remove sender roles directly, without CloudFormation. They assume `OrganizationAccountAccessRole` in the sending account from `arlpsu-govcloud`. Use them when a StackSet does not fit, for example if a role with the same name already exists.

| Script | What it does |
|---|---|
| `Add-SesSenderRole.ps1` | Creates the role and its policy. Refuses to overwrite an existing role |
| `Remove-SesSenderRole.ps1` | Deletes the role and its inline policy |
| `Add-SesRecipient.ps1` | Starts verification of one recipient in the sending account |
| `Remove-SesRecipient.ps1` | Deletes one recipient identity |
| `Undo-SesOnboarding.ps1` | Removes the role, recipients, and optionally the SCP attachment in one pass |

Preview with `-WhatIf` first. For example:

```powershell
./scripts/aws/Add-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -FromAddress alerts@aws.arl.psu.edu -WhatIf
```

Remove `-WhatIf` and answer the prompt to run it. A role created this way is not owned by a stack, so Step 1 and Step 2 of the walkthrough would fail on it with "role already exists" until you remove it.

## What has been tested

| Item | Status |
|---|---|
| Domain verification, DKIM, MAIL FROM | Done, `SUCCESS` (2026-11-29) |
| SPF, DKIM, DMARC on a delivered message | Tested. Evidence: `aws/govcloud/ses/evidence/2026-11-29/test-email-headers.md` |
| Cross-account send, approved role | Tested from ARL-ITS-Sandbox |
| Unapproved role denied | Tested. Not known whether the identity policy or the SCP did it |
| `ses:FromAddress` lock | Tested 2026-11-29. A wrong From is denied for `SendEmail` and `SendRawEmail`. Raw messages with a different header From were accepted, but the recipient's inbox showed the envelope From, so SES replaced the header. Checked in Outlook only |
| StackSet deploy and update (CLI) | Deployed to ARL-ITS-Sandbox, updated (`update-stack-set` changed the From address and the role condition), and removed on 2026-11-29. IAM changes to the deployed role from the sandbox admin were all denied |
| StackSet from ARL-ITS (delegated administrator), CLI | Tested 2026-12-22 in ARL-ITS-Sandbox: create, deploy, send as the role, wrong From denied, SSO administrator edit and delete denied, remove, delete. `update-stack-set` from ARL-ITS worked for a template change on 2026-12-22. A parameter change was not run |
| StackSet in the console | **Not yet walked through.** Steps are written from the CLI test and the CloudFormation console layout. Screen labels may differ. Correct this guide the first time you use it |
| Drift detection, per-account parameter overrides, a second account | Not tested |
| Scripts | Run live in ARL-ITS-Sandbox, including `-DetachScp` (2026-11-29). The SCP was re-attached afterward |
| Production access (out of the SES sandbox) | Not requested. Every sending account is in the sandbox |
| Per-message send log | Built, tested, dropped, and removed from AWS 2026-11-30. A send that names a configuration set logs, and a send that does not is not logged (two tests). Nothing can force the set. See `../../govcloud/docs/ses-send-log-options.md` |
| Bounce and complaint alarms | Not built. They would need a configuration set on every send, the same limit as the log |
| CloudTrail confirmation of sends | CloudTrail does not log `SendEmail` (event history only) |
| Attached SCP scope | ARL-ITS-Sandbox and GIDS-Nimbus |

Until production access is sorted out, a sending account can send only to recipients verified in that account, or to `success@simulator.amazonses.com`.

## Known gaps

The design doc, Section 6, has the full list. The ones that matter to operators:

- Production access per account.
- Sending an attachment. SES `SendEmail` accepts an attachments list (shown in the CLI help), and the role policy allows it, but no attachment has been sent yet.
- There is no record of individual messages. CloudTrail does not log `SendEmail`, and nothing can force a sender to name a configuration set. CloudTrail does show who assumed a sender role and who changed it. The options for adding a log are in `../../govcloud/docs/ses-send-log-options.md`.
- No bounce or complaint alarms, for the same reason.
- The StackSet console steps and drift behavior (above).

Until 2026-11-29, any account administrator could get around the role protection by creating a role named `stacksets-exec-*`. That is fixed at the organization root (`../../govcloud/docs/guardrails-stacksets-exec-fix.md`). If you change `ARL-Guardrails-Global`, rerun the bypass test described there.

## Editing the diagrams

Both PNGs have the editable diagram embedded. Edit the `.drawio` file next to each, or open the PNG in draw.io, then export again. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-architecture.png shared-email-sending-architecture.drawio
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-deployment.png shared-email-sending-deployment.drawio
```
