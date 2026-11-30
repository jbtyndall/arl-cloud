# Shared Email Sending: Admin Guide

Last updated: 2026-11-30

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
| **SES sandbox** | The default SES limit. A sandbox account can send only to addresses verified in that account. |

## Solution overview

### How a message gets sent

![Shared Email Sending architecture](images/shared-email-sending-architecture.png)

1. A workload in the sending account assumes the role `ARL-SES-Sender-<name>`.
2. The workload calls SES `SendEmail` with the ARL-ITS domain identity as the sender identity.
3. The identity policy `AllowApprovedSenderRoles` checks the caller. Only roles named `ARL-SES-Sender-*` in our organization are allowed.
4. SES signs the message with DKIM and delivers it. SPF, DKIM, and DMARC pass.
5. If the sender named the configuration set `arl-ses-send-log`, SES also publishes Send, Delivery, Bounce, and Complaint events. The sending account forwards them to ARL-ITS, where they land in an S3 bucket about 5 minutes later. See [Find out who sent a message](#find-out-who-sent-a-message).

Three things limit what a sender can do:

- **The role is locked to one From address.** The role's policy uses the `ses:FromAddress` condition, so a send with any other From address is denied.
- **The SCP `ARL-Deny-SES-Send-Except-Approved`** (p-iyjam8nn) blocks SES sending from any other role in the account. It is attached to ARL-ITS-Sandbox only.
- **The SCP `ARL-Guardrails-Global`** (p-fk8c2yj2, attached at the organization root) stops account administrators from editing or deleting `ARL-*` roles. A sender role cannot be loosened by someone in the sending account.

The domain has no MX record, so replies bounce. Alerts should leave Reply-To blank and say the address is not monitored. DMARC policy is `p=none`.

### How a sending account gets set up

![Shared Email Sending deployment](images/shared-email-sending-deployment.png)

You do all of the work in the `arlpsu-govcloud` account. You never sign in to the sending account.

1. You create a StackSet in arlpsu-govcloud from the template `aws/govcloud/ses/ses-sender-role-stackset.yaml`. The StackSet holds the sender name and the From address.
2. You deploy the StackSet to the sending account. CloudFormation creates a stack instance there.
3. The stack instance creates the role `ARL-SES-Sender-<name>`.

Each sending account also gets one stack from a second StackSet, `ARL-SES-Send-Log-Forwarder` (template `aws/govcloud/ses/ses-send-log-forwarder.yaml`). It creates the configuration set `arl-ses-send-log` and forwards its events to ARL-ITS. It is a separate StackSet because the sender StackSet makes one stack per role, and two roles in one account would collide on the set name. The account needs it once, however many senders it has, and it works for roles created with the scripts too.

You will also see a role named `stacksets-exec-<hash>` appear in the sending account. CloudFormation creates it and uses it to build the stack. Leave it alone. It comes back every time you deploy.

Why a StackSet instead of creating the role by hand:

- One template file defines the role, so every sender looks the same.
- You deploy from one account. There is no switching into a privileged role in each sending account.
- Removing a sender is one action, and it cleans up after itself.
- The role belongs to the stack. We tested editing it from inside the sending account as an administrator, and every IAM change was denied.

One StackSet makes one sender: one name and one From address. Another From address means another StackSet. You can deploy the same StackSet to more than one account, but those accounts then share the same From address.

## Prerequisites

- Access to `arlpsu-govcloud` (117021256943) with AdministratorAccess, through the AWS access portal.
- The 12-digit account ID of the sending account.
- A short name for the role, using letters, numbers, and hyphens (up to 40 characters). The role becomes `ARL-SES-Sender-<name>`.
- The one From address the role may use, at `aws.arl.psu.edu`, for example `alerts@aws.arl.psu.edu`.
- A copy of `aws/govcloud/ses/ses-sender-role-stackset.yaml` from this repository on the machine where you run the browser. For the log, also `aws/govcloud/ses/ses-send-log-forwarder.yaml`.

Check that the sending account is in the organization and is not suspended. A StackSet can only deploy to active accounts in the organization.

## Walkthrough: add a sending account

### Step 1: Create the StackSet

You do this once per sender. If the StackSet already exists, go to Step 2.

1. Sign in to the AWS access portal and open the `arlpsu-govcloud` account.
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
10. Under **Capabilities**, check the box that says CloudFormation might create IAM resources with custom names. The template creates a named IAM role, so this is required.
11. Under **Auto-deployment**, choose **Deactivated**. We add accounts one at a time on purpose.
12. Choose **Next**, then **Submit**.

This only saves the template and parameters. Nothing is created in any account yet.

### Step 2: Deploy it to the sending account

1. Open the StackSet `ARL-SES-Sender-<name>`.
2. Choose **Actions**, then **Add new stacks to StackSet**.
3. Under **Deployment targets**, choose **Deploy to organizational units (OUs)**.
4. In **Organizational unit ID**, enter `r-tgcj`. This is the organization root. It looks odd, but service-managed StackSets always target an OU. The account list in the next step narrows it to one account.
5. Set **Account filter** to **Intersection**, and enter the sending account's 12-digit ID in the account numbers box. Intersection means "only this account, if it falls under the OU."
6. Under **Specify regions**, choose **US GovCloud (US-West)**.
7. Choose **Next**, review, and **Submit**.

Check the account ID twice. A wrong ID deploys a role into the wrong account.

### Step 3: Add the send log forwarder

Do this once per sending account. Skip it if the account already has a stack instance in `ARL-SES-Send-Log-Forwarder`. The account then logs sends that name the configuration set `arl-ses-send-log`.

1. If the StackSet `ARL-SES-Send-Log-Forwarder` does not exist, create it the way Step 1 does, with these differences. Upload `ses-send-log-forwarder.yaml`. Name it `ARL-SES-Send-Log-Forwarder`. Leave the `LogEventBusArn` parameter at its default. Check the IAM capabilities box. Choose **Deactivated** for auto-deployment.
2. Deploy it to the sending account the way Step 2 does: OU `r-tgcj`, account filter **Intersection**, the account ID, Region **US GovCloud (US-West)**.
3. Wait for **CURRENT** on the **Stack instances** tab.

The ARL-ITS side (StackSet `ARL-SES-Send-Log`) is already deployed and does not change per account.

These console steps are written from the CLI test and have not been walked through, the same caveat as Step 1.

### Step 4: Confirm it worked

1. Open the StackSet and choose the **Stack instances** tab.
2. Wait for the instance to show **CURRENT**. Refresh the page every so often.
3. If it shows **FAILED** or **OUTDATED**, open the instance and read the status reason. See Troubleshooting.

When it shows CURRENT, the role `ARL-SES-Sender-<name>` exists in the sending account. Check the forwarder StackSet the same way.

### Step 5: Have the requester verify recipients

Every new sending account is in the SES sandbox. It can only send to addresses verified in that account. The requester does this in the sending account:

1. Open **Amazon SES** in the `us-gov-west-1` Region.
2. Choose **Identities**, then **Create identity**, then **Email address**.
3. Enter the recipient's address and create it.
4. The recipient clicks the link in the email AWS sends. The identity status changes to **Verified**.

To test without a real mailbox, send to `success@simulator.amazonses.com`.

### Step 6: Hand off to the requester

Send the requester the user guide (`../user-guide/shared-email-sending.md`) and tell them the role name. The user guide has the send command, which names the configuration set. Tell them sends that skip it are not logged. If you want to test the send yourself, the CLI command is in the Advanced section.

### Step 7: Attach the SCP (optional)

Attach `ARL-Deny-SES-Send-Except-Approved` only after the sender role exists. If you attach it first, the account's workloads lose SES. Test in a sandbox account before any real one.

1. Sign in to `arlpsu-govcloud` and open **AWS Organizations**.
2. Choose **Policies**, then **Service control policies**, then `ARL-Deny-SES-Send-Except-Approved`.
3. On the **Targets** tab, choose **Attach**, pick the sending account, and attach.

### Step 8: Log the change

Every write above changes AWS. Add an entry to Section 10 of the design doc (`../../govcloud/docs/centralized-ses-email-sending.md`) in the same format as the existing entries. Include the account, both StackSet names, the From address, and the date.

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

1. Sign in to `arlpsu-govcloud`, Region US-West, and open the StackSet.
2. Choose **Actions**, then **Delete stacks from StackSet**.
3. Use the same targets as the deploy: **Deploy to organizational units**, OU `r-tgcj`, account filter **Intersection**, the account ID, Region **US GovCloud (US-West)**. Leave **Retain stacks** unchecked.
4. Wait for the instance to disappear from the **Stack instances** tab.
5. If no accounts remain in the StackSet, choose **Actions**, then **Delete StackSet**.
6. If the account had the SCP attached and no other sender role remains, detach it (Organizations > the SCP > **Targets**).
7. If the account has no sender roles left, delete its stack instance from `ARL-SES-Send-Log-Forwarder` the same way (an unused forwarder is harmless, so this is optional).
8. Log the change (Step 8 above).

Recipient identities the team verified in its own SES stay. Remove them only if the team asks.

### Find out who sent a message

![Shared Email Sending send log](images/shared-email-sending-send-log.png)

The send log records every message that named the configuration set `arl-ses-send-log`. It does not record the person. Use the log for the message, then CloudTrail for the person.

1. Sign in to `ARL-ITS` (890884507059), Region US-West, and open **S3**. Open the bucket `arl-ses-send-events-890884507059-us-gov-west-1`.
2. Open `events/`, then the folders for the year, month, and day (UTC). Files appear about 5 minutes after the send. Download the files for that day.
3. Open them in a text editor and search for the message ID, the recipient, the subject, or the From address. Each file holds many records joined together with no line breaks, so search rather than read.
4. Note four fields from the Send record: `account`, the role name in `ses:caller-identity`, `time`, and `ses:source-ip`. A Delivery, Bounce, or Complaint record for the same `messageId` says what happened to the message.
5. Sign in to the account named in `account`, open **CloudTrail**, then **Event history**. Set **Lookup attributes** to **Event name** = `AssumeRole`, and set the time range around the send.
6. Find the event where the role in **Resources** matches the role name. **User name** or the event's `userIdentity` is the person or the service that assumed it, and the source IP should match the log's.

Limits:

- The role's credentials last up to the session duration, and an application can reuse them, so the `AssumeRole` can be hours before the send. Widen the time range.
- If an application assumed the role, the user is a service role, not a person. Ask the owner of the account.
- Event history goes back 90 days.
- A send that skipped the configuration set is not in the log at all.

An example record is in the design doc, item 20. The record has no body text, only headers.

### Do not edit the stack in the sending account

CloudFormation lets you start an update on a StackSet-owned stack from inside the sending account. It fails, and the stack ends up in `UPDATE_ROLLBACK_FAILED` while the StackSet still looks healthy. The role is not changed. If this happens, delete the stack instance from `arlpsu-govcloud` (see Remove a sending account), and deploy it again.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Stack instance is **FAILED** and the reason mentions the role already exists | A role named `ARL-SES-Sender-<name>` already exists in the account, for example from an earlier manual setup | Remove the old role (see Advanced, scripts), then deploy again |
| Stack instance is **FAILED** and the reason mentions permissions | The `stacksets-exec-*` role is missing or blocked, or the account is not in the organization | Check the account ID and that the account is active. If it persists, open a ticket with the status reason |
| Stack instance is stuck in **OUTDATED** after you edit the StackSet | The update did not reach that account | Open the instance for the reason. Retry from the StackSet |
| Create StackSet says the template is invalid | The `FromAddress` is not at `aws.arl.psu.edu`, or the name has characters other than letters, numbers, and hyphens | Fix the parameter |
| `AccessDeniedException` naming `identity/<recipient>` in the sending account | Either the role policy `Resource` is limited to the central identity ARN, or the From address does not match `ses:FromAddress`. The error text is the same for both | The template sets `Resource` to `*`. Confirm the From address matches the lock |
| `AccessDeniedException` from a role not named `ARL-SES-Sender-*` | Working as designed | Use the approved role |
| `MessageRejected: Email address is not verified` | The account is in the SES sandbox and the recipient is not verified there | Step 5, or request production access |
| `Configuration set <arl-ses-send-log> does not exist` | The account has no stack instance in `ARL-SES-Send-Log-Forwarder` | Step 3 |
| A message was sent but is not in the log | The sender did not name the configuration set, the forwarder is not deployed in that account, or less than about 5 minutes have passed | Check each. Sends that skip the set are never logged |
| Send fails with no identity found | Cross-account sends need the identity ARN | Pass `arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu` |
| Cannot edit or delete the role as an SSO admin | `ARL-Guardrails-Global` blocks it, by design | Change the StackSet instead |
| Recipient sees `[External]` in the subject | Mail flow tag added by ARL mail | Expected |
| Replies bounce | No MX on `aws.arl.psu.edu` | Expected. Leave Reply-To blank |

## Advanced: the AWS CLI

Everything above can be done from a terminal. These commands were run against GovCloud on 2026-11-29. Run them one at a time.

First sign in: `! aws sso login --profile arlpsu-govcloud`. The commands below are for Git Bash from the repository root. Always pass `--profile`, because the default profile has no credentials.

### Create the StackSet and deploy to an account

```
aws cloudformation create-stack-set --stack-set-name ARL-SES-Sender-Alerts --template-body file://aws/govcloud/ses/ses-sender-role-stackset.yaml --parameters ParameterKey=SenderName,ParameterValue=Alerts ParameterKey=FromAddress,ParameterValue=alerts@aws.arl.psu.edu --capabilities CAPABILITY_NAMED_IAM --permission-model SERVICE_MANAGED --auto-deployment Enabled=false --profile arlpsu-govcloud --region us-gov-west-1
aws cloudformation create-stack-instances --stack-set-name ARL-SES-Sender-Alerts --deployment-targets OrganizationalUnitIds=r-tgcj,Accounts=<ACCOUNT_ID>,AccountFilterType=INTERSECTION --regions us-gov-west-1 --profile arlpsu-govcloud --region us-gov-west-1
```

`r-tgcj` is the organization root. `AccountFilterType=INTERSECTION` limits the deployment to the account you list.

### Add the send log forwarder to an account

```
aws cloudformation create-stack-set --stack-set-name ARL-SES-Send-Log-Forwarder --template-body file://aws/govcloud/ses/ses-send-log-forwarder.yaml --capabilities CAPABILITY_NAMED_IAM --permission-model SERVICE_MANAGED --auto-deployment Enabled=false --profile arlpsu-govcloud --region us-gov-west-1
aws cloudformation create-stack-instances --stack-set-name ARL-SES-Send-Log-Forwarder --deployment-targets OrganizationalUnitIds=r-tgcj,Accounts=<ACCOUNT_ID>,AccountFilterType=INTERSECTION --regions us-gov-west-1 --profile arlpsu-govcloud --region us-gov-west-1
```

Run the first command once. Run the second once per account. Check progress with `list-stack-instances` as below. The ARL-ITS side is `ARL-SES-Send-Log`, deployed from `aws/govcloud/ses/ses-send-log.yaml` to account 890884507059. Update it with `update-stack-set` and the same `--deployment-targets` form, using `Accounts=890884507059`.

### Read the send log

```
aws s3 ls s3://arl-ses-send-events-890884507059-us-gov-west-1/events/year=2026/month=11/day=29/ --profile arl-its-govcloud --region us-gov-west-1
aws s3 cp s3://arl-ses-send-events-890884507059-us-gov-west-1/events/year=2026/month=11/day=29/<FILE_NAME> - --profile arl-its-govcloud --region us-gov-west-1
```

The first lists the files for one UTC day. The second prints one file. Records inside a file are not separated by newlines.

### Check progress

```
aws cloudformation list-stack-instances --stack-set-name ARL-SES-Sender-Alerts --profile arlpsu-govcloud --region us-gov-west-1
```

Look for `"Status": "CURRENT"`.

### Remove an account and the StackSet

```
aws cloudformation delete-stack-instances --stack-set-name ARL-SES-Sender-Alerts --deployment-targets OrganizationalUnitIds=r-tgcj,Accounts=<ACCOUNT_ID>,AccountFilterType=INTERSECTION --regions us-gov-west-1 --no-retain-stacks --profile arlpsu-govcloud --region us-gov-west-1
aws cloudformation delete-stack-set --stack-set-name ARL-SES-Sender-Alerts --profile arlpsu-govcloud --region us-gov-west-1
```

### Attach or detach the SCP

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
aws cloudformation update-stack-set --stack-set-name ARL-SES-Sender-Alerts --use-previous-template --parameters ParameterKey=SenderName,UsePreviousValue=true ParameterKey=FromAddress,ParameterValue=alerts2@aws.arl.psu.edu --capabilities CAPABILITY_NAMED_IAM --profile arlpsu-govcloud --region us-gov-west-1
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

The scripts do not create the log forwarder. An account onboarded this way still needs Step 3 to log its sends, and it works the same for scripted roles.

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
| StackSet in the console | **Not yet walked through.** Steps are written from the CLI test and the CloudFormation console layout. Screen labels may differ. Correct this guide the first time you use it |
| Drift detection, per-account parameter overrides, a second account | Not tested |
| Scripts | Run live in ARL-ITS-Sandbox, including `-DetachScp` (2026-11-29). The SCP was re-attached afterward |
| Production access (out of the SES sandbox) | Not requested. Every sending account is in the sandbox |
| Send log (configuration set, EventBridge, Firehose, S3) | Tested 2026-11-29 from ARL-ITS-Sandbox. A send naming the set produced Send and Delivery records in the ARL-ITS bucket about 5 minutes later, and the sandbox `AssumeRole` event in CloudTrail named the person. Not tested: a send without the set (not logged), a bounce or complaint record, an attachment, a second sending account, the Step 3 console steps |
| Bounce and complaint alarms | Not built |
| CloudTrail confirmation of sends | CloudTrail does not log `SendEmail` (event history only) |
| Attached SCP scope | ARL-ITS-Sandbox only |

Until production access is sorted out, a sending account can send only to recipients verified in that account, or to `success@simulator.amazonses.com`.

## Known gaps

The design doc, Section 9, has the full list. The ones that matter to operators:

- Production access per account.
- Sending an attachment. SES `SendEmail` accepts an attachments list (shown in the CLI help), and the role policy allows it, but no attachment has been sent yet.
- The send log only records sends that name the configuration set `arl-ses-send-log`. IAM cannot require it, so a sender who leaves it out is not logged. CloudTrail does not log `SendEmail` either (none found after several test sends). CloudTrail does show who assumed a sender role and who changed it.
- The log bus in ARL-ITS accepts events from any account in the organization, so an account with `events:PutEvents` rights could write fake records. Records are also joined with no line breaks in each S3 file.
- Whether the log counts as controlled data (it holds recipient addresses and subjects), and the retention Cybersecurity wants, are not confirmed. The bucket expires files after 365 days and uses SSE-S3.
- No bounce or complaint alarms yet. See design doc item 20.
- The StackSet console steps and drift behavior (above).

Until 2026-11-29, any account administrator could get around the role protection by creating a role named `stacksets-exec-*`. That is fixed at the organization root (`../../govcloud/docs/guardrails-stacksets-exec-fix.md`). If you change `ARL-Guardrails-Global`, rerun the bypass test described there.

## Editing the diagrams

All three PNGs have the editable diagram embedded. Edit the `.drawio` file next to each, or open the PNG in draw.io, then export again. In PowerShell, from this folder:

```powershell
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-architecture.png shared-email-sending-architecture.drawio
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-deployment.png shared-email-sending-deployment.drawio
& "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe" -x -f png -s 2 --embed-diagram -o images/shared-email-sending-send-log.png shared-email-sending-send-log.drawio
```
