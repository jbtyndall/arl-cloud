# Nimbus: pull from the Quartermaster commercial S3 bucket

Last updated: 2026-12-21

## Overview

Nimbus needs to read data from an S3 bucket owned by Quartermaster. Quartermaster's bucket is in commercial AWS. Nimbus is in AWS GovCloud (US).

The two sit in separate AWS partitions (`aws` and `aws-us-gov`), and each AWS account belongs to one partition. AWS documents that you cannot create a role to delegate access between a GovCloud account and a standard AWS account, and that you cannot directly copy the contents of a GovCloud bucket to or from another AWS Region. In practice, an ARN or account ID from Nimbus is not useful in a commercial bucket policy, and S3 Replication is not an option.

## Solution

Superseded on 2026-12-21: Quartermaster delivers through an SQS queue, so the pull is now a queue consumer. See `proposed-design.md` for the current proposal and diagram. The `aws s3 sync` design below is the original plan.

Quartermaster issues read-only credentials. Nimbus uses them to pull the data over the public S3 endpoint and lands it in a landing bucket.

![Architecture](quartermaster-s3-architecture.png)

1. The pull job sends HTTPS (443) requests over the internet to Quartermaster's S3 endpoint.
2. Quartermaster's read-only IAM user authenticates and reads the source bucket.
3. The pull job copies the files into the landing bucket.

The pull is `aws s3 sync` or `aws s3 cp`. It runs on the Nimbus side, so Nimbus controls the schedule and the destination.

## Delivery details (received from Quartermaster 2026-12-21)

Quartermaster (Eric Hunt) built the delivery side. It is event-driven, so the pull should consume the queue and not list or sync the bucket.

| Item | Value |
|---|---|
| Commercial account | 917675236642, us-east-1 |
| Bucket | `lions-917675236642-us-east-1-an`, files under `ais/` and `mda/` (example `mda/2026/12/21/11/QSX0691.zip`) |
| Queue | `https://sqs.us-east-1.amazonaws.com/917675236642/lions-object-events` |
| IAM user | `arn:aws:iam::917675236642:user/lions-consumer` |
| Access key ID | `AKIA5LKNU3URHUOGHZSW` (secret key sent separately, goes in Secrets Manager only) |
| Key rotation | Every 90 days. Next rotation by 2027-03-21. Quartermaster sends the new key ahead of time. |
| Bucket permissions | List (including versions), `GetObject`, `GetObjectVersion`, `DeleteObject` (key only, no `versionId`). No upload. |
| Queue permissions | `ReceiveMessage`, `DeleteMessage`, `ChangeMessageVisibility`, `GetQueueAttributes`, `GetQueueUrl` |
| Transport | HTTPS only |

Message and processing rules:

- The body is a plain S3 event notification (no SNS wrapper). Use `Records[].s3.object.key` (URL-encoded, decode it) and `Records[].s3.object.versionId`.
- Events fire for new objects only, never for deletes. Delivery is at least once and unordered, so dedupe on key plus `versionId`.
- Rewritten files (common for MDA between 02:00 and 03:00 ET) arrive as new versions with their own events. Treat them as new files.
- Processing loop: long-poll `ReceiveMessage` (20 seconds), `GetObject` with the event's `versionId`, optionally `DeleteObject` by key, then `DeleteMessage` only after success.
- Unacknowledged messages reappear after 15 minutes. Use `ChangeMessageVisibility` for large files.
- An `s3:TestEvent` message is deleted without processing.
- Messages live in the queue 14 days, but deleted object versions are purged from S3 after 7 days. A message older than 7 days for a deleted file will fail.
- A message that fails 5 times goes to Quartermaster's dead-letter queue and alerts them.
- `DeleteObject` hides the file and keeps the data 7 days. Deleted files are not re-delivered.
- Backlog starts at 2026-12-21 09:20 ET. Earlier history needs a request to Quartermaster.

Network impact: the pull needs HTTPS (443) egress to both the S3 endpoint (`lions-917675236642-us-east-1-an.s3.us-east-1.amazonaws.com` or `s3.us-east-1.amazonaws.com`) and `sqs.us-east-1.amazonaws.com`. The NETM request below must name both.

### Read-only checks (2026-12-21, from John's workstation, profile `lions-consumer`)

The workstation skips TLS inspection, so this proves the key and permissions, not the production network path.

- `sts get-caller-identity` returned `user/lions-consumer` in 917675236642. The key works.
- Unsigned `curl` to the bucket hostname returned 403 (bucket exists). Unsigned `curl` to the SQS queue URL returned 404 (endpoint reachable, not a meaningful queue test).
- Bucket at about 09:22 ET: 51 objects, 381.5 MiB, all under `mda/`. Nothing under `ais/` yet. 20 `.zip` files (380.3 MiB, largest 209 MiB, next largest 38 MiB) and 31 small `.parquet` files under `mda/YYYY/MM/DD/HH/tbls/` (about 1.1 MiB total).
- Queue attributes: 51 messages visible, 0 in flight, visibility timeout 900 seconds, retention 14 days, long poll 20 seconds, dead-letter after 5 receives.
- The queue uses SSE-KMS with a customer key (`KmsMasterKeyId` 4ef8e678-ecfd-4970-8ac3-eeb0a6feec1d). `ReceiveMessage` needs `kms:Decrypt` on that key, and Eric's permission list does not mention it. Not tested, because a receive counts toward the 5-receive limit. Ask Eric to confirm.
- The queue policy denies receive, delete, and visibility changes to everyone except `lions-consumer` and a user `hunteri`. A second consumer or a test principal on our side would be denied.
- The queue is fed by an SNS topic, but Eric states there is no SNS wrapper in the message body (raw delivery). Confirm on the first real message.

### Access tests (2026-12-21, from John's workstation, profile `lions-consumer`)

- The bucket uses SSE-KMS (key `779efff3-f5e5-43b3-bcad-30d5ec10ec45`). `GetObject` on a 39 KB parquet file worked, so the key can decrypt the bucket's KMS key. The test file was deleted from the workstation.
- `ReceiveMessage` worked on the SQS-KMS queue, so the key can also decrypt the queue's KMS key. One message was received with a visibility timeout of 0 and not deleted. It was `mda/2026/12/21/11/tbls/sm_QSX0692_mda_artifacts.parquet`. Its receive count was 3 after the test, so it has 2 more tries before it goes to Quartermaster's dead-letter queue.
- The message body is a plain S3 event with no SNS wrapper, as Eric said. The fields are `Records[].s3.object.key` and `versionId`.
- Not tested: `DeleteMessage`, `DeleteObject`, and the network path from the Nimbus VPC.

### Nimbus VPC re-check (2026-12-21, read-only, `gids-nimbus-govcloud`)

- `vpc-0660f5cd346717899` has no internet gateway and no NAT gateway. Its default route goes to `tgw-09af6fe19682dc2ec`.
- It has three subnets, all /25: `10.251.81.0/25` (us-gov-west-1a, 46 free addresses), `10.251.81.128/25` (1b, 45 free), and `10.251.84.0/25` (1c, 113 free). The two /24s in IT-235152 are the VPC ranges. The subnets are smaller.
- The consumer Lambda can be limited to one subnet, for example `10.251.84.0/25`, which would cut the firewall source from two /24s to one /25.

### Historical backfill (announced by Quartermaster 2026-12-21)

Quartermaster is loading history through the same bucket and queue. No consumer changes, but the volume is far larger than the first snapshot showed.

| Batch | Files | Size | Status |
|---|---|---|---|
| Sep 21 | 1,998 | about 14 GB | In the queue |
| Dec 1-21 | 52,486 | about 450 GB | In the queue |
| Sep 22-30 | about 30,000 | 220 GB | After we catch up |
| October | about 84,000 | 845 GB | After we catch up |
| November | about 81,000 | 660 GB | After we catch up |

- Total is about 250,000 files and 2.2 TB. Average file is about 8.5 MB.
- Queue depth read at 2026-12-21: 63,599 messages (more than the file count because S3 sends some events twice during big loads), 0 in flight.
- The current batch must be worked through by 2027-01-04, because messages expire after 14 days. Quartermaster extends the window on request.
- Backfilled files arrive in no date order, and live files keep arriving alongside them.
- Quartermaster loads the next batch only after we say the current queue is caught up.

## What Quartermaster must provide (original ask, now superseded by the delivery details)

| Item | Why |
|---|---|
| Bucket name, region, and prefix to read | Where the data is |
| A dedicated read-only IAM user with an access key, shared securely (not email or Teams) | The credentials Nimbus uses. See the policy below. |
| Whether the bucket uses SSE-KMS | If it does, the user also needs `kms:Decrypt` on the key |
| Any source IP or VPC endpoint restrictions on the bucket | These would block the pull unless Nimbus's public address is allowed. We will supply the address if needed. |

Create a new IAM user for this, not a key on an existing user. An existing user's key carries all of that user's permissions. A dedicated user can be scoped to one bucket and deleted when the transfer ends. Never use root keys.

Policy for the IAM user, with the bucket name filled in:

```json
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["s3:GetObject","s3:ListBucket"],"Resource":["arn:aws:s3:::<bucket-name>","arn:aws:s3:::<bucket-name>/*"]}]}
```

In the console, the key use case is "Application running outside AWS."

## What Nimbus provides

- A landing bucket with Block Public Access on.
- Secure storage for the access key, rotation on a schedule, and deletion when the transfer ends.
- Outbound HTTPS access to the S3 endpoint.

## Alternatives considered

| Option | Why not (for now) |
|---|---|
| Pre-signed URLs | One URL per object, so it does not suit "everything in the bucket". Good for a few large archives. Valid up to 7 days when signed with IAM user keys, and no longer than the session when signed with temporary credentials. The URL is a bearer token, so share it securely. |
| IAM Roles Anywhere | Keyless and short-lived. AWS documents it as supported in GovCloud, though automatic CRL distribution-point checking is not available there (import CRLs instead). It needs a trust anchor, profile, and role on Quartermaster's side and an X.509 certificate on ours. Not tested here. Worth raising if long-lived keys are a problem. |
| Bucket policy locked to Nimbus's public IP | No credentials, but anything behind that address can read the bucket. Weak for anything sensitive. Untested. |
| Quartermaster pushes into Nimbus | Nimbus would have to issue credentials to an outside party. |

## Status

- The cross-partition mechanics are proven in a test environment.
- Not yet proven: the production network path, SSE-KMS, and Roles Anywhere.
- Quartermaster delivered the bucket, queue, and access key ID on 2026-12-21. Secret key is coming separately.
- NETM egress ticket IT-235152 filed 2026-12-21 (cc Paul Singerman).
  - NETM (Matt N.) sent it to InfoSec, calling it a large exfiltration and a broad request. John replied that the data is inbound and narrowed the S3 hostname to the exact bucket.
  - InfoSec (Devon Burke) asked whether VPC endpoints were evaluated. John answered that they do not work across partitions.
  - Waiting on InfoSec approval and NETM implementation.
- Open: NETM egress exception, consumer design approval, Secrets Manager secret, rotation reminder.

## References

AWS documentation, checked 2026-12-18:

- [Sharing objects with presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/ShareObjectPreSignedURL.html) (console limit 12 hours, CLI and SDK limit 7 days)
- [Download and upload objects with presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html) (credential types and expiry, bearer-token warning, restricting by source IP)
- [Security best practices in IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html) (temporary credentials for workloads, when long-term keys are acceptable)
- [What is IAM Roles Anywhere](https://docs.aws.amazon.com/rolesanywhere/latest/userguide/introduction.html)
- [AWS Identity and Access Management in AWS GovCloud (US)](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-iam.html) (no role delegation between GovCloud and standard accounts, Roles Anywhere supported)
- [Amazon S3 in AWS GovCloud (US)](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-s3.html) (no direct copy between GovCloud buckets and other Regions)
- [Identify AWS resources with ARNs](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference-arns.html) (partitions)
