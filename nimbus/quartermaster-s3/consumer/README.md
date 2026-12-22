# Quartermaster consumer (operations guide)

Last updated: 2026-12-22

Status: built and tested locally. **Not deployed.** Design and diagram: `../proposed-design.md`.

Alert emails (2026-12-22): the notifier Lambda, the failure logging, and the template changes are built and the 54 local tests pass. **Nothing is deployed.** The notifier needs the `ARL-SES-Sender-Alerts` role in the Nimbus account (663684808208) and that role does **not exist right now**. It was created and then removed on 2026-12-22 while the StackSet method was being sorted out. It gets deployed as a StackSet from arlpsu-govcloud, per the admin guide. See `aws/govcloud/docs/centralized-ses-email-sending-change-log.md`. `jbt8@arl.psu.edu` is a verified SES recipient in Nimbus. Still undecided: the packaging bucket, the subnet, and the landing bucket name.

## What it does

A Lambda runs every 5 minutes. It reads the partner's queue (Quartermaster, commercial AWS), copies each new file into the Nimbus landing bucket, and then removes the message from the queue. If a file fails, the message stays in the queue and is retried on a later run. It never deletes anything in the partner's bucket.

Everything you may need to change is a stack parameter. Nothing needs a code change. The parameters and their defaults are at the top of `quartermaster-consumer.yaml`.

## First-time setup (after the stack exists)

The stack creates the secret empty. Put the partner's key in it once.

1. Open Secrets Manager in the console, in us-gov-west-1, and open the secret `quartermaster/lions-consumer`.
2. Choose **Retrieve secret value**, then **Edit**.
3. Choose **Plaintext** and paste this, with the real values. Do not paste the key anywhere else.

```
{"access_key_id": "AKIA...", "secret_access_key": "..."}
```

4. Save. The next run uses it. No restart is needed.
5. Make sure the alert address is verified in SES in this account (see Alerts below), or no alert emails arrive.

## Rotate the key (every 90 days)

The partner emails a new key ahead of time. Edit the secret the same way as above and replace both values. The next run uses the new key. The old key stops working on the partner's schedule, so do this before then.

## Pause and resume

Pause (the consumer stops starting new runs, a running one finishes):

```
aws events disable-rule --name quartermaster-lions-schedule --profile <profile> --region us-gov-west-1
```

Resume:

```
aws events enable-rule --name quartermaster-lions-schedule --profile <profile> --region us-gov-west-1
```

This makes the stack differ from its template until the next stack update. A pause longer than the stalled-alarm window (6 hours by default) raises the stalled alarm. That is expected.

## Alarms

Each alarm sends a plain-language HTML email from `alerts@aws.arl.psu.edu` to the `AlertToAddress` given at deploy time, and sends a second email when it clears. The email lists the failed files and the reason, so nobody needs to open the logs.

How it works: the alarms publish to an SNS topic, which runs the notifier Lambda (`notifier/`). The notifier reads the last few hours of the consumer's log, then sends through SES by assuming the `ARL-SES-Sender-Alerts` role in this account. It runs outside the VPC on purpose, so an alarm about a broken network path does not depend on that path.

The subject prefix and the three subjects are stack parameters (`SubjectPrefix`, `FailureSubject`, `OldMessagesSubject`, `StalledSubject`). Subjects look like `[ALARM] LIONS: A file could not be copied`. `{hours}` in a subject is replaced with the alarm's hours.

The account is in the SES sandbox, so the alert address must be a verified identity here. To add one: SES, Identities, Create identity, Email address, then click the link AWS emails to that address. To send to unverified addresses, request SES production access first.

If an alert email does not arrive, open the log group `/aws/lambda/quartermaster-lions-notifier`. Each email sent is one INFO line with the subject and the SES message ID. A `Failed to send` line names the error.

| Alarm | Means | What to check |
|---|---|---|
| `quartermaster-lions-failures` | A file failed to copy, or a whole run failed | The email names each file and the reason. If it does not, open the log group `/aws/lambda/quartermaster-lions-consumer` and search for `copy_failed` or `run_failed` |
| `quartermaster-lions-old-messages` | A message has waited over 120 hours (5 days) | The partner deletes old file versions after 7 days. Find out why the consumer is behind, fix it, and tell the partner if files may have been lost |
| `quartermaster-lions-stalled` | Nothing was saved for 6 hours while messages are waiting, or the consumer did not run | Check the schedule is enabled, the key in the secret is current, and the firewall still allows the partner. See the log group |

Log lines are `key=value`. Useful ones:

- `action=create` is a file saved. It lists the file, version, and size.
- `action=skip` is a file not needed, because the landing bucket already had it or a newer version.
- `action=copy_failed` is a failure. The message stays in the queue and is retried. The line carries `failure={...}` with the file `key`, `version`, a `category` (`key_rejected`, `partner_unreachable`, `landing_denied`, or `other`), and the raw `error`. The alert email is built from it.
- `action=run_failed` is a failure that stopped the whole run, with the same `failure={...}` fields and no file.
- `action=near_dead_letter` means a message has failed 4 times. One more and the partner's dead-letter queue takes it, and the partner is alerted. Fix the cause now.
- `action=run_end` is the run's totals.

## Common problems

| Symptom | Likely cause |
|---|---|
| Every run fails with `Secret ... has no value` or `is not valid JSON` | The secret is empty or not in the format above |
| `InvalidClientTokenId` or `SignatureDoesNotMatch` from SQS or S3 | The key is wrong or was rotated by the partner. Update the secret |
| `Connect timeout` or `Connection reset` to the partner | The ITS firewall is blocking it. This needs the NETM firewall exception (IT-235152) |
| Messages pile up but nothing fails | The schedule is disabled, or runs are not starting. Check the rule and Lambda concurrency |
| A file is in the landing bucket with an older date than expected | By design. The consumer never replaces a newer version with an older one |

## What it never does

- It never writes to or deletes from the partner's bucket. The partner's key cannot upload anyway.
- It never logs the key.
- The landing bucket is kept if the stack is deleted (`DeletionPolicy: Retain`). Delete it by hand only when the data is no longer needed.

## Deploy (not yet run)

Follows the pattern in `aws/govcloud/docs/firewall-monitoring.md`. Needs an S3 bucket the deploying role can write to for the Lambda package. Which bucket to use in the Nimbus account is not decided.

Package:

```
aws cloudformation package --profile <deploy-profile> --region us-gov-west-1 --template-file nimbus/quartermaster-s3/consumer/quartermaster-consumer.yaml --s3-bucket <packaging-bucket> --s3-prefix quartermaster-consumer --output-template-file nimbus/quartermaster-s3/consumer/packaged.yaml
```

Deploy (fill in the VPC, subnet, bucket name, and alert address). The stack uses the role `ARL-SES-Sender-Alerts`, which must already exist in the account (see `aws/govcloud/docs/centralized-ses-email-sending.md`):

```
aws cloudformation deploy --profile <deploy-profile> --region us-gov-west-1 --stack-name nimbus-quartermaster-consumer --template-file nimbus/quartermaster-s3/consumer/packaged.yaml --capabilities CAPABILITY_IAM --parameter-overrides VpcId=vpc-0660f5cd346717899 SubnetIds=<subnet-id> LandingBucketName=<bucket-name> AlertToAddress=<address>
```

## Tests

```
python -m unittest discover -s nimbus/quartermaster-s3/consumer/tests
```

## Remove when the transfer ends

Delete the stack, then delete the landing bucket by hand if the data is no longer needed, and ask the partner to delete the IAM user.
