# Shared Email Sending: Send Log Options

Last updated: 2026-11-30

| | |
|---|---|
| **Status** | Dropped from Shared Email Sending on 2026-11-30. Built and tested in `ARL-ITS-Sandbox`, then removed from AWS the same day. Not in use by any team |
| **Why dropped** | It logs only the senders who name the configuration set, and nobody will. AWS gives us no way to force it |
| **Parent design** | `centralized-ses-email-sending.md` (decision 7 points here) |
| **Diagram** | `images/shared-email-sending-send-log.png`, editable source `shared-email-sending-send-log.drawio` |
| **Templates** | `aws/govcloud/ses/ses-send-log.yaml` and `aws/govcloud/ses/ses-send-log-forwarder.yaml` |

This document keeps the research and the working build, so the idea can be picked up again if someone requires a per-message record. It ends with the two ways to make logging work.

## What it does

CloudTrail does not record `SendEmail` or `SendRawEmail`. Lookups in ARL-ITS-Sandbox found none after several sends. Only event history was checked, not trail data-event selectors. SES event publishing is the only thing that records each message.

![Shared Email Sending send log](images/shared-email-sending-send-log.png)

1. Sending account: `send-email` with `ConfigurationSetName=arl-ses-send-log`.
2. The set's event destination `send-events-to-eventbridge` publishes send, delivery, bounce, and complaint events to the account's default event bus.
3. Rule `ARL-SES-Send-Events-Forward`, using role `ARL-SES-Events-Forward`, forwards them to ARL-ITS.
4. ARL-ITS: bus `arl-ses-send-events`, then rule `ARL-SES-Send-Events-To-Firehose` using role `ARL-SES-Events-Bus-Firehose`.
5. Firehose stream `arl-ses-send-events` (300 s or 5 MB buffer), then bucket `arl-ses-send-events-890884507059-us-gov-west-1`. The bucket uses SSE-S3, a 365-day expiry, `Retain` on delete, and objects under `events/year=/month=/day=/`.

SES looks for the configuration set in the account that calls `SendEmail`. The SES EventBridge destination supports only the default bus of the sending account, so each sending account needs its own set and forwarder.

The ARL-ITS side is StackSet `ARL-SES-Send-Log`. The sending-account side is StackSet `ARL-SES-Send-Log-Forwarder`, deployed once per account. It is separate from the sender-role StackSet because that one makes one stack per role, and two roles in one account would collide on the set name. The console and CLI steps are in the git history of `aws/docs/admin-guide/shared-email-sending.md` (Step 3 and the Advanced section) from before 2026-11-30.

## What was tested

Sandbox, 2026-11-29. A send from `ARL-SES-Sender-LogTest` in ARL-ITS-Sandbox that named the set put a Send record and a Delivery record in the ARL-ITS bucket about 5 minutes later. The Firehose buffer accounts for the delay. A direct put-record on the stream also took about 5.5 minutes.

Each record has the sending account, From address, recipients, subject, message ID, source IP, and `ses:caller-identity`. The caller identity is the role name, not the person. There is no body text.

To tie a message to a person, find the record, then look up `AssumeRole` for that role in that account's CloudTrail near the send time. In the test, the matching event came two seconds earlier. It named `jh.jbt8@arl.psu.edu` through the SSO AdministratorAccess role, with the same source IP. Credentials can be reused until they expire, so widen the window. CloudTrail event history covers 90 days.

## Why it cannot be forced

The log covers only sends that name the configuration set. These attempts to remove that requirement failed or are not possible.

| Attempt | Result |
|---|---|
| Set `arl-ses-send-log` as the default configuration set on the `aws.arl.psu.edu` identity in ARL-ITS | Does not apply to cross-account sends. Test 6 (2026-11-29) sent without a set and nothing was logged. Test 9 (2026-11-30, message ID `010a01a22cb77b96-22003c95-9502-47b5-8de7-76c902ee3918-000000`) repeated it with the identity ARN as the From identity, and nothing reached the bucket in 10 minutes of polling. The bucket was empty because the 2026-11-30 cleanup had deleted the earlier test objects. Test 9 caveat: it is one send, with no positive control in the same run. The AWS documentation does not say outright that the identity default is ignored for cross-account sends. The conclusion comes from the two tests |
| Require the set in IAM | The AWS Service Authorization Reference lists no condition key for a configuration set (the page was read only to character 100,000 of 106,195). IAM cannot require an optional parameter. `SendEmail` has a `configuration-set` resource type, so a policy can limit which sets a sender may name, but that does not force one. Not tested in IAM |
| Name the central set from a sending account | Fails with "Configuration set arl-ses-send-log does not exist". The set must exist in the sending account (test 7) |
| Read the log from CloudTrail | CloudTrail does not log `SendEmail` |

SES has no organization-wide or account-wide send hook. So with direct SES calls, logging is opt-in.

## The two options

### Option A: senders name the configuration set

Keep what was built. Every sending account gets the forwarder StackSet, and every sender passes `ConfigurationSetName=arl-ses-send-log`.

- **Cost:** low. It is built and tested.
- **Result:** the log covers senders who follow the user guide. It does not cover someone who skips the set, by accident or on purpose.
- **Fit:** troubleshooting and bounce handling for cooperative senders. It is not an audit control. Do not describe it as one.
- **Needs:** the user guide and every code sample must name the set. Each onboarding must include the forwarder (the sender StackSet cannot, see above). Operators must check the forwarder exists, or senders get "Configuration set does not exist".

### Option B: wrap sending in a Lambda

Sender roles lose `ses:SendEmail` and `ses:SendRawEmail`. They get permission to call one function in ARL-ITS. The function sends through SES with the configuration set forced, and it logs the caller.

- **Cost:** high. ITS would own a Lambda, its request format, its permissions, and its failure modes.
- **Result:** every message is logged, because there is no other way to send. This is the only design that can satisfy "log every outbound message."
- **Fit:** an audit requirement, for example from Cybersecurity under NIST 800-171.
- **Design points to settle before building:**
  - **Caller identity.** A direct `lambda:InvokeFunction` does not pass the caller's ARN to the function. Use a Lambda function URL with `AWS_IAM` auth or API Gateway with IAM auth, and read the caller from the request context. Not tested.
  - **Cross-account permission.** The function needs a resource policy that admits `ARL-SES-Sender-*` roles in the organization, for example with `aws:PrincipalOrgID` and a role-name condition.
  - **Where the set lives.** The function runs in ARL-ITS, the same account as the identity. The set and the Firehose destination there already work for sends made from ARL-ITS. The forwarder StackSet would not be needed.
  - **Existing controls.** The identity policy `AllowApprovedSenderRoles` and the SCP `ARL-Deny-SES-Send-Except-Approved` match `ARL-SES-Sender-*`. The function's role must either match that pattern or the policies need a new rule. The SCP would then also deny direct sends from sender roles in attached accounts, which is the intent.
  - **From lock.** The `ses:FromAddress` condition on the sender role no longer applies. The function must enforce one From address per caller itself.
  - **Attachments and raw MIME.** The request format must carry them. Lambda payload limits apply (6 MB synchronous request).
  - **Callers.** Senders can no longer use the SES SDK, SMTP, or the CLI send command directly. The user guide would need new examples.
- **Hybrid:** leave direct sends as they are, and offer the function for senders who need an audit trail. This keeps the gap for everyone else.

## Limits that apply to either option

- **The log bus accepts events from any account in the organization.** An account with `events:PutEvents` rights could write fake records. Narrowing the bus policy to onboarded accounts means editing it for every account. Option B removes the forwarder and this limit.
- **Records have no separator.** EventBridge to Firehose concatenates JSON objects in each S3 file with no newline. A reader must split on `}{"version"` or parse a stream.
- **Not verified:**
  - Whether a raw message with an attachment logs differently.
  - What a `Reject` event looks like (not subscribed).
  - Whether the log content is controlled data under NIST 800-171. It holds recipient addresses and subjects.
  - The retention Cybersecurity requires.
  - Whether S3 should use a KMS key instead of SSE-S3.
- **No bounce or complaint alarms were built.** They would need the same set.

## Bringing it back

1. Pick an option and confirm the requirement with Cybersecurity first.
2. For Option A, restore the Send Log sections from the git history of the admin and user guides, deploy `ARL-SES-Send-Log` to ARL-ITS, and deploy `ARL-SES-Send-Log-Forwarder` to each sending account.
3. For Option B, design the function (see the points above), then remove `ses:Send*` from `ses-sender-role-stackset.yaml`.
4. Record every change in `centralized-ses-email-sending-change-log.md`.

## Cleanup when it was dropped

Everything was removed on 2026-11-30, and the removal was checked afterward. Nothing from the log is deployed.

- The identity default configuration set on `aws.arl.psu.edu` was cleared. It now reads `null`, and the identity is still verified.
- StackSet `ARL-SES-Send-Log-Forwarder`: instance deleted from ARL-ITS-Sandbox (882729674333), then the StackSet.
- StackSet `ARL-SES-Send-Log`: instance deleted from ARL-ITS (890884507059), then the StackSet.
- The log bucket `arl-ses-send-events-890884507059-us-gov-west-1` was retained by the stack. It held no objects or versions, so it was deleted.
- Checked afterward: no `ARL-SES-Events*` roles, no Firehose streams, no custom event bus, no `/arl/ses*` log group, no `arl-ses-send-log` configuration set, and no SES stacks in either account.

The templates `ses-send-log.yaml` and `ses-send-log-forwarder.yaml` stay in the repository so the build can be redeployed.
