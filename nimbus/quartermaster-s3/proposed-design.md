# Proposed design: Nimbus consumer for the Quartermaster delivery

Last updated: 2026-12-21

Status: built and tested locally (see `consumer/`). Not deployed. Alert emails through shared SES are built (notifier Lambda in `consumer/notifier/`) but blocked on the Nimbus SES sender role, which does not exist yet (see `consumer/README.md`). Waiting on the NETM egress ticket (IT-235152), a packaging bucket in the Nimbus account, and the decisions at the bottom.

![Architecture](quartermaster-s3-consumer.png)

Source: `quartermaster-s3-consumer.drawio`. Background and Quartermaster's delivery details are in `README.md`.

## How it works

Quartermaster drops each new file in its delivery bucket. S3 sends an event for the file to a queue. Nimbus runs a small program on a schedule that reads the queue, downloads the files, and saves them in a Nimbus bucket.
i
1. **Start.** An EventBridge rule starts the consumer Lambda on a schedule.
2. **Get access key.** The Lambda reads Quartermaster's access key from Secrets Manager each run. When the key rotates, someone updates the secret and nothing is redeployed.
3. **Poll queue.** The Lambda asks the queue for messages. Each message names a file and its version. The request goes out over the internet, because GovCloud and commercial AWS cannot talk privately. The Nimbus VPC has no internet gateway or NAT, so the traffic leaves through the ARL-ITS transit gateway and firewall. That is why the NETM ticket is needed.
4. **Download files.** For each message, the Lambda downloads that exact file version from the delivery bucket.
5. **Save file.** The Lambda writes the file to the Nimbus landing bucket.
6. **Logs and alarms.** The Lambda logs each file and each failure to CloudWatch. Alarms tell the sysadmins when it stops working.

Only after step 5 succeeds does the Lambda delete the message from the queue. If anything fails, the message reappears after 15 minutes and the next run retries it.

## Why a scheduled Lambda

- Lambda cannot use this queue as a built-in trigger, because the queue is in another account and partition. Something has to poll it, and a scheduled Lambda is the least to operate. There is no server to patch.
- Files are small enough for Lambda. The 20 zips in the first snapshot averaged 19 MB, and the largest was 209 MiB. The Lambda streams each file straight into the landing bucket and does not fill its disk.
- Runs overlap (up to 3 at once, each copying 5 files in parallel) and drain the queue in parallel. The 465 GB backlog is about 54,000 files due by 2027-01-04, so one worker is too slow.

## Failure and operations

- **Duplicates.** Quartermaster says delivery is at least once, and the backfill sends some events twice. The landing key is the file's key. The Lambda records the source's modified time on each saved file and skips a file when the landing bucket already holds the same or a newer version. That also stops an old version that arrives late from overwriting a newer one, since the partner sends events in no order. Two workers handling the same message just write the same file twice.
- **Test messages.** The Lambda deletes `s3:TestEvent` messages without processing them.
- **Dead-letter limit.** A message that fails 5 times goes to Quartermaster's dead-letter queue, and we cannot redrive it. The Lambda uses short network timeouts, stops a run cleanly before the Lambda time limit, and takes only as many messages as it can finish, so a firewall stall does not burn receives.
- **Alarms.** Quartermaster alerts only on their dead-letter queue. We watch our own: Lambda errors, no successful file in a set time, and the age of the oldest message the Lambda received (from each message's sent time, since we cannot see their CloudWatch and `GetQueueAttributes` has no age). The queue depth comes from `GetQueueAttributes`.
- **Key rotation.** Every 90 days, next by 2027-03-21. Quartermaster sends the new key. The operator updates the secret. There is no code change.
- **Cleanup at the end.** Delete the Lambda, rule, secret, and alarms when the transfer ends, and remove the `lions-consumer` profile from John's workstation.

## Decisions needed

| Question | Recommendation |
|---|---|
| Delete files from Quartermaster's bucket after copying? | Decided 2026-12-21: no. The consumer never calls `DeleteObject`. |
| Landing bucket versioning for rewritten MDA files (new versions of the same key) | Enable versioning so both copies are kept. Confirm with whoever uses the data. |
| What happens to the data after it lands (about 2.2 TB in total)? Retention and who reads it | Nimbus decides. This sets storage cost and lifecycle rules. |
| Schedule and number of parallel workers | Start with every 5 minutes and a few workers. Tune against the real rate. |

## Not yet verified

- The firewall path from the Nimbus VPC. The 2026-12-18 test from the sandbox VPC was reset by the firewall (see `poc-results.md`).
- Whether the key can decrypt the queue's KMS key. The first real receive will tell. Ask Quartermaster first.
- The exact firewall product name on the diagram. It reflects ITS's firewall as described in earlier notes.
- Uploading a streamed file to the landing bucket with the real boto3 client. The unit tests use fake clients. The source-side calls (`head_object` by version, virtual-hosted addressing, the SQS endpoint) were tested against the real partner bucket.
- The stack has not been deployed, so the Lambda, the alarms, and the metric math have not run.
