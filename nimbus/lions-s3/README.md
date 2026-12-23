# LIONS file delivery to Nimbus

Last updated: 2026-12-23

Status: in operation. The schedule is on since 2026-12-22 (19:27 Eastern). The September 21, September 22 to 30, and December 1 to 21 batches are copied. October is in progress (2026-12-23, 17:10 Eastern). November is not sent yet. The automatic dead-letter retry that this document describes is not deployed yet (2026-12-23).

This document is for the Nimbus team. It explains what the solution does, how to run it, and what it costs. Design history and decisions are in `proposed-design.md`.

## What it does

LIONS is an outside system in commercial AWS. It writes data files to its own S3 bucket. This solution copies each new file into a Nimbus bucket in AWS GovCloud (US).

- It runs on its own, every 5 minutes.
- It copies the newest version of each file.
- It never changes or deletes anything in the LIONS bucket.
- It sends an email when something goes wrong. The email names the file and the reason.

![Architecture](lions-s3-consumer.png)

## How it works

1. A schedule starts the consumer program (an AWS Lambda function) every 5 minutes.
2. The consumer reads the LIONS access key from Secrets Manager.
3. The consumer asks the LIONS queue for new messages. Each message names one file.
4. The consumer downloads that file from the LIONS bucket.
5. The consumer saves the file in the Nimbus landing bucket and checks the size.
6. The consumer deletes the queue message only after the file is saved.
7. If a file fails, the message stays in the queue. A later run tries again. If every file in a batch fails, the run stops.
8. An alarm starts the notifier program when the copy fails, falls behind, or stops.
9. The notifier sends an email through the shared ARL email service.

Traffic to LIONS leaves through the ARL-ITS transit gateway and firewall. NETM allowed it in ticket IT-235152.

## What is deployed

Two CloudFormation stacks in the Nimbus account (663684808208, `us-gov-west-1`).

| Stack | Template | What it creates |
|---|---|---|
| `lions-storage` | `consumer/lions-storage.yaml` | The landing bucket and its policy |
| `lions-consumer` | `consumer/lions-consumer.yaml` | The consumer, the notifier, the schedule, the secret, the alarms, and the dashboard |

The landing bucket has its own stack on purpose. The bucket holds your data. It stays if you delete the consumer stack.

| Item | Name |
|---|---|
| Landing bucket | `lions-landing-663684808208-us-gov-west-1-an` |
| Secret | `lions/consumer` |
| Consumer function | `lions-consumer` |
| Notifier function | `lions-notifier` |
| Schedule | `lions-schedule` |
| Alarms | `lions-failures`, `lions-old-messages`, `lions-stalled` |
| Dashboard | `lions` |

Both stacks carry the tags `Project=LIONS`, `Owner=pgs16`, `Purpose=LIONS file delivery to Nimbus`, and `CreatedBy=jbt8`. Set them with `--tags` on every deploy. CloudFormation copies them to the resources.

## Who can read the files

Anyone in the Nimbus account who has S3 permission on the landing bucket. The bucket is private. It blocks public access and accepts only TLS connections. Files keep the same path that LIONS uses, for example `mda/2026/12/21/11/QSX0691.zip`.

## LIONS delivery details

| Item | Value |
|---|---|
| LIONS account | 917675236642 (commercial, `us-east-1`) |
| Bucket | `lions-917675236642-us-east-1-an` |
| Queue | `https://sqs.us-east-1.amazonaws.com/917675236642/lions-object-events` |
| IAM user | `lions-consumer` |
| Access key ID | `AKIA5LKNU3URHUOGHZSW` |
| Key rotation | Every 90 days. Next by 2027-03-21 |
| LIONS contact | Eric Hunt |

## Daily use

### Dashboard

Open the CloudWatch dashboard `lions` in the GovCloud console. It shows:

- Files saved in the last 24 hours.
- Files waiting in the LIONS queue.
- The age of the oldest waiting message, in hours.
- The age of the LIONS key, in days. It goes back to 0 when you save a new key in the secret. It measures when you installed the key. Rotate by day 90.
- Files saved, files skipped, and messages that failed, over time.
- Consumer runs and errors.
- The state of the three alarms.

During the backfill, watch "Files waiting in the queue". It must go down. LIONS loads the next batch only after you tell them the queue is caught up.

### Alarm emails

Each alarm sends an email from `alerts@aws.arl.psu.edu`. It sends a second email when the problem is gone. A "resolved" email means one hour passed with no failure.

| Alarm | What it means | What to do |
|---|---|---|
| `lions-failures` | A file failed to copy, or a whole run failed | Read the email. It names each file and the reason. See "Problems and fixes" below |
| `lions-old-messages` | A message has waited more than 120 hours (5 days) | LIONS deletes old file versions after 7 days. Find out why the copy is behind. Fix it. Tell LIONS if files may be lost |
| `lions-stalled` | No file was saved for 6 hours while messages are waiting. It does not detect a consumer that does not run | Check that the schedule is on, the key in the secret is current, and the firewall allows LIONS |

LIONS puts a message in its dead-letter queue (`lions-object-events-dlq`) after 5 failed tries. A failing file reaches that limit in about 1 hour. Fix the cause when the first email arrives.

You do not copy those files by hand. Each run of the consumer takes up to 10 dead-letter messages, copies the files, and deletes the messages. A file that still fails is tried again. LIONS removes a message 14 days after it first sent it.

If LIONS no longer has a file, you get one email and the consumer deletes the message. Ask LIONS to send the file again.

To count the dead-letter messages, run this command with the LIONS key.

```
aws sqs get-queue-attributes --profile lions-consumer --region us-east-1 --queue-url https://sqs.us-east-1.amazonaws.com/917675236642/lions-object-events-dlq --attribute-names ApproximateNumberOfMessages
```

### Problems and fixes

| Symptom | Likely cause and fix |
|---|---|
| Every run fails with `Secret ... has no value` or `is not valid JSON` | The secret is empty or has the wrong format. Set it as shown in "Set the LIONS key" |
| The email says the LIONS key was rejected | LIONS changed the key. Ask LIONS for the new key. Update the secret |
| The email says LIONS could not be reached | The network or firewall is blocking the connection. Ask NETM |
| The email says the landing bucket denied access | A permission changed on the landing bucket or its encryption key. Check the bucket policy |
| Messages pile up but nothing fails | The schedule is off, or runs do not start. No alarm detects this today. Check the rule `lions-schedule` |
| The email says LIONS no longer has a file | LIONS removed the file or that version of it. Ask LIONS to send it again |
| A file in the bucket is older than expected | By design. The consumer never replaces a newer version with an older one |
| No alert email arrives | Open the log group `/aws/lambda/lions-notifier`. An `alert_email_failed` line names the error |

## Tasks

### Set the LIONS key (first time)

The stack creates the secret empty.

1. Open Secrets Manager in the GovCloud console, Region `us-gov-west-1`.
2. Open the secret `lions/consumer`.
3. Choose **Retrieve secret value**, then **Edit**.
4. Choose **Plaintext**. Paste the JSON below with the real values.
5. Choose **Save**.

```
{"access_key_id": "AKIA...", "secret_access_key": "..."}
```

The next run uses the new value. You do not restart anything. Do not paste the key anywhere else.

### Rotate the LIONS key (every 90 days)

LIONS makes the new key. The Nimbus team installs it.

1. LIONS sends the new key to the Nimbus team. LIONS also gives the date when the old key stops working.
2. Open the secret `lions/consumer`. Choose **Edit**.
3. Replace both values with the new key.
4. Choose **Save**.
5. Wait for the next run. Check that the dashboard shows no failures. The key age goes back to 0.
6. Tell LIONS that the new key works.

Do steps 1 to 5 before the old key stops working. If you are late, the alarm `lions-failures` sends an email that says the key was rejected.

The Nimbus team has not named the owner of this task yet. See "Open items".

### Test with one file

Use this after a key rotation or a firewall change. It copies the file named in one queue message, then stops. You cannot select the file. This test does not read the dead-letter queue.

```
aws lambda invoke --profile <profile> --region us-gov-west-1 --function-name lions-consumer --cli-binary-format raw-in-base64-out --payload '{"max_messages": 1}' --cli-read-timeout 0 result.json
```

Open `result.json`. A good result shows `"files_saved": 1` or `"files_skipped": 1`, and `"messages_failed": 0`. If it failed, read the log group `/aws/lambda/lions-consumer`.

### Pause and resume the copy

To pause, run this command. A run that is already working finishes.

```
aws events disable-rule --name lions-schedule --profile <profile> --region us-gov-west-1
```

To resume, run this command.

```
aws events enable-rule --name lions-schedule --profile <profile> --region us-gov-west-1
```

A pause sends no email. Do not depend on a stack update to turn the rule on again. Run `enable-rule`.

### Change the alert recipients

Run the consumer deploy command again with a new `AlertsToAddress`. Separate addresses with commas. While the account is in the SES sandbox, each address must be a verified SES identity in this account. To verify one: open SES, choose **Identities**, **Create identity**, **Email address**, then choose the link in the email AWS sends.

### Change the subnets

The consumer runs in these subnets, set by the parameter `NetworkSubnetIds`:

| Subnet | Range | Zone |
|---|---|---|
| `subnet-07d8abc9b9777c2d0` | `10.251.81.0/25` | 1a |
| `subnet-0c372148b9a502c63` | `10.251.81.128/25` | 1b |
| `subnet-0f563198031fa7f8e` | `10.251.84.0/25` | 1c |

The firewall rule allows only `10.251.81.0/24` and `10.251.84.0/24`. Ask NETM to allow any other range first. Then run the consumer deploy command again with the new `NetworkSubnetIds`.

### Turn versioning on or off

The landing bucket keeps every saved version of a file when `LandingBucketVersioning` is `Enabled` (the default). Set it to `Suspended` in the storage stack to stop. Versions that already exist stay.

S3 removes incomplete uploads after 7 days (`LandingBucketIncompleteUploadDays` in the storage stack). No saved file expires.

## Deploy

Run all commands from the root of the `arl-cloud` repository. Replace `<profile>` with your AWS profile for the Nimbus account.

1. Deploy the storage stack.

```
aws cloudformation deploy --profile <profile> --region us-gov-west-1 --stack-name lions-storage --template-file nimbus/lions-s3/consumer/lions-storage.yaml --parameter-overrides LandingBucketName=lions-landing-663684808208-us-gov-west-1-an --tags Project=LIONS Owner=pgs16 "Purpose=LIONS file delivery to Nimbus" CreatedBy=jbt8
```

2. Install the libraries the consumer needs. This downloads them from the ARL Artifactory copy of PyPI and puts them in the `lambda` folder. Git ignores them. The Nimbus VPC is not involved, and the deployed functions download nothing.

```
python -m pip install --requirement nimbus/lions-s3/consumer/lambda/requirements.txt --target nimbus/lions-s3/consumer/lambda --index-url https://artifactory.arl.psu.edu/artifactory/api/pypi/pypi/simple --platform manylinux2014_x86_64 --implementation cp --python-version 3.14 --only-binary=:all: --upgrade
```

3. Install the libraries the notifier needs.

```
python -m pip install --requirement nimbus/lions-s3/consumer/notifier/requirements.txt --target nimbus/lions-s3/consumer/notifier --index-url https://artifactory.arl.psu.edu/artifactory/api/pypi/pypi/simple --platform manylinux2014_x86_64 --implementation cp --python-version 3.14 --only-binary=:all: --upgrade
```

4. Package the program code. This uploads the code to the packaging bucket `lions-packaging-663684808208-us-gov-west-1-an`.

```
aws cloudformation package --profile <profile> --region us-gov-west-1 --template-file nimbus/lions-s3/consumer/lions-consumer.yaml --s3-bucket lions-packaging-663684808208-us-gov-west-1-an --s3-prefix lions-consumer --output-template-file nimbus/lions-s3/consumer/packaged.yaml
```

5. Deploy the consumer stack. The first time, keep `ConsumerScheduleState=DISABLED`. The secret is empty until you set it.

```
aws cloudformation deploy --profile <profile> --region us-gov-west-1 --stack-name lions-consumer --template-file nimbus/lions-s3/consumer/packaged.yaml --capabilities CAPABILITY_IAM --parameter-overrides NetworkVpcId=vpc-0660f5cd346717899 NetworkSubnetIds=subnet-0f563198031fa7f8e,subnet-07d8abc9b9777c2d0,subnet-0c372148b9a502c63 LandingBucketName=lions-landing-663684808208-us-gov-west-1-an AlertsToAddress=jbt8@arl.psu.edu ConsumerScheduleState=DISABLED --tags Project=LIONS Owner=pgs16 "Purpose=LIONS file delivery to Nimbus" CreatedBy=jbt8
```

6. Set the LIONS key. See "Set the LIONS key (first time)".
7. Run step 5 again with `ConsumerScheduleState=ENABLED`. The schedule turns on. Do not only remove the value. The command keeps the last value that you do not pass.

Requirements: the role `ARL-SES-Sender-Alerts` must exist in the account. It does. The deploy needs permission to create IAM roles, because the stack creates two.

## Settings you can change

Every setting is a stack parameter. No change needs a code change. The full list with defaults is in `proposed-design.md`, section "Parameters".

## Cost estimate

Prices come from the AWS Price List for AWS GovCloud (US-West), read on 2026-12-22. They are list prices in US dollars, before tax. The numbers are estimates.

### Assumptions

- The backfill is 2.2 TB (2,200 GB) in about 250,000 files.
- New data after the backfill is about 643 GB and 75,000 files each month. This comes from the December 1 to 21 load (450 GB in 21 days).
- The landing bucket has no expiry. Nothing is deleted.
- The consumer runs every 5 minutes. A run with an empty queue lasts about 22 seconds.
- A busy run copies 5 to 25 MB per second. One test run of 100 files (914 MB) copied 9.8 MB per second, about 1 file per second (2026-12-22).
- Versioning is on. The estimate does not count extra versions of rewritten files. Their number is not known.

### Monthly cost without storage

| Item | Cost per month |
|---|---|
| Consumer function, idle runs (8,640 runs) | $3.17 |
| Secrets Manager (1 secret and its reads) | $0.44 |
| CloudWatch custom metrics (6) | $1.80 |
| CloudWatch alarms (up to 8 alarm metrics) | $1.04 |
| CloudWatch dashboard | $3.00 |
| Logs (under 0.1 GB) | $0.05 |
| Alert email and SNS | Under $0.01 |
| **Total** | **About $9.50** |

I did not find the GovCloud price for a dashboard. The $3.00 is the commercial price.

### One-time backfill

| Item | Cost |
|---|---|
| Consumer function compute (88,000 to 440,000 seconds at 1 GB) | $1.47 to $7.33 |
| S3 requests (about 760,000 writes and 1,000,000 reads) | $4.21 |
| Logs | $0.04 |
| **Total** | **About $6 to $12** |

### Storage, the main cost

S3 Standard costs $0.039 per GB per month. The bucket grows by about 643 GB each month, so the cost grows by about $25 each month until someone deletes data or adds an expiry rule.

| Time | Stored | Storage cost per month |
|---|---|---|
| After the backfill | 2.2 TB | $86 |
| After 6 more months | 6.1 TB | $236 |
| After 12 more months | 9.9 TB | $387 |

Each month after the backfill also costs about $1 for S3 requests and $0.40 to $2.10 for extra compute.

### Total

| Period | Estimate |
|---|---|
| First month (backfill) | About $100 to $110 |
| First month after the backfill | About $97 to $99, growing about $25 each month |

### Not included

- Data transfer out of the LIONS account. LIONS pays this. I did not price it.
- Transit gateway and firewall data charges in ARL-ITS. I did not price them.
- Extra stored versions of rewritten files.
- The shared email service and the existing log and VPC endpoints.

## Remove

1. Ask LIONS to delete the IAM user `lions-consumer`.
2. Delete the stack `lions-consumer`. This removes the consumer, the schedule, the alarms, and the secret.
3. Delete the stack `lions-storage` only if you no longer need the files. The bucket has `DeletionPolicy: Retain`, so you must also empty and delete the bucket by hand.
4. Remove the `lions-consumer` profile from any workstation.

## Open items

- Name the person on the Nimbus team who rotates the LIONS key. Next rotation is due by 2027-03-21.
- Choose the final alert recipients. Today it is one address. The account is in the SES sandbox.
- Decide who reads the data and whether to add an expiry rule. The cost section shows the effect.

## Contacts

- LIONS: Eric Hunt.
- Project owner: pgs16.
- Solution builder: John Tyndall, ARL Cloud Architect.
- Firewall: NETM, ticket IT-235152.

## Related files

| File | Content |
|---|---|
| `proposed-design.md` | Design, parameters, decisions, requirements table, and history |
| `consumer/README.md` | Code layout, log format, and tests for developers |
| `poc-results.md` | Results of the proof of concept |
| `email-thread-and-reply.md` | Email thread with LIONS |
