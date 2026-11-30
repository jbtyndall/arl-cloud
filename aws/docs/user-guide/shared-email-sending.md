# Shared Email Sending: User Guide

Last updated: 2026-11-30

Use this when an application or script in your ARL AWS GovCloud account needs to send email, such as alerts or notifications. You get to send as an address like `alerts@aws.arl.psu.edu` without setting up your own domain, DKIM, or DNS.

## What you get

- One approved sender address at `@aws.arl.psu.edu`.
- An IAM role in your account, `ARL-SES-Sender-<name>`, that your application uses to send.
- Mail that passes SPF, DKIM, and DMARC.

## What you don't get

- **Replies.** Nobody reads the address. Don't set a Reply-To, and add a line to your message such as "This address is not monitored."
- **Any From address you like.** The role is locked to the one address ITS approves for you.
- **Mail to anyone yet.** Your account starts in the SES sandbox. You can send only to addresses verified in your account (see below). Production access is not set up yet, so ask ITS if you need to reach people who haven't been verified.
- **An unmodified subject.** ARL mail flow adds `[External]` to the subject on arl.psu.edu mailboxes.

## How to request it

There is no request form yet. Submit an ITS ticket and include:

1. Your AWS account name and 12-digit account ID.
2. What the email is for and which application sends it.
3. The From address you want (for example `alerts@aws.arl.psu.edu`). ITS may adjust it.
4. Who receives the mail (names and email addresses), and whether it goes outside ARL.
5. About how many messages per day, and the highest burst you expect.
6. Whether it is automated or sent by a person, and whether the data is unclassified.
7. Who in your group owns it and should hear about problems.

ITS creates the role and tells you its name.

## Verify your recipients

While your account is in the sandbox, each recipient must be verified in your account.

1. In your account, open SES (Amazon Simple Email Service) in the `us-gov-west-1` region.
2. Identities > Create identity > Email address. Enter the recipient's address and create it.
3. The recipient gets an email from AWS and clicks the link. The identity status changes to Verified.

To test without a real mailbox, send to `success@simulator.amazonses.com`.

## Send an email

Have your application assume the `ARL-SES-Sender-<name>` role, then call SES with the central identity ARN. The ARN is required. Without it SES looks for the domain in your account and fails.

AWS CLI example:

```powershell
aws sesv2 send-email --region us-gov-west-1 --from-email-address alerts@aws.arl.psu.edu --from-email-address-identity-arn arn:aws-us-gov:ses:us-gov-west-1:890884507059:identity/aws.arl.psu.edu --configuration-set-name arl-ses-send-log --destination ToAddresses=you@arl.psu.edu --content "Simple={Subject={Data=Test},Body={Text={Data=This address is not monitored.}}}"
```

Run it with credentials from the sender role. In code, set the same fields: `FromEmailAddress`, `FromEmailAddressIdentityArn`, `ConfigurationSetName`, `Destination`, and `Content`.

Always set `ConfigurationSetName` to `arl-ses-send-log`. ITS creates that set in your account when it sets up your role.

## Sends are logged

Every message that names the configuration set is logged. The log records the sending account and role, the From address, the recipients, the subject, the time, and whether the message was delivered, bounced, or drew a complaint. It does not record the message body. ITS uses the log to answer "who sent this?" and to investigate problems. Don't put secrets in the subject line.

## If it doesn't work

| What you see | What to do |
|---|---|
| Access denied | The From address must match the one ITS approved, and you must be using the sender role. Check both, then open a ticket |
| Email address is not verified | Verify the recipient in your account (above) |
| Configuration set does not exist | Your account does not have the log set yet. Open a ticket and ITS will add it |
| Message arrives with `[External]` in the subject | Normal |
| Reply bounces | Normal. Nobody reads the address |

When you open a ticket, include the time (UTC), the error text, and the account ID.
