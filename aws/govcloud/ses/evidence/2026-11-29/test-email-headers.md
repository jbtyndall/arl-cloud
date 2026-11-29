# SES test email headers, 2026-11-29

Message sent from ARL-ITS (890884507059) through the `aws.arl.psu.edu` domain identity, `us-gov-west-1`.

| Item | Value |
|---|---|
| Sent | 2026-11-29 14:26:38 UTC (`sesv2 send-email`, profile `arl-its-govcloud`) |
| MessageId | `010a01a227b373d3-b72cdd06-4475-4a48-8f03-271d0225e2b3-000000` |
| From | `alerts@aws.arl.psu.edu` (no address identity exists for it) |
| To | `jbt8@arl.psu.edu` |
| Received by Exchange Online | 2026-11-29 14:26:43 UTC |

Relevant headers, copied from the received message. Tenant and mailbox routing headers are omitted:

```
Authentication-Results: spf=pass (sender IP is 23.249.210.13)
 smtp.mailfrom=bounce.aws.arl.psu.edu; dkim=pass (signature was verified)
 header.d=aws.arl.psu.edu;dmarc=pass action=none
 header.from=aws.arl.psu.edu;compauth=pass reason=100
Received-SPF: Pass (protection.outlook.com: domain of bounce.aws.arl.psu.edu
 designates 23.249.210.13 as permitted sender)
 helo=d210-13.smtp-out.us-gov-west-1.amazonses.com
DKIM-Signature: ... s=sdvfq6rvzaxwgfucu47mu3mgo4rhuawh; d=aws.arl.psu.edu; ...
DKIM-Signature: ... s=svqxdmab3pzvbk7aipfqvsskh7dz6s56; d=amazonses.com; ...
From: alerts@aws.arl.psu.edu
Return-Path: 010a01a227b373d3-b72cdd06-4475-4a48-8f03-271d0225e2b3-000000@bounce.aws.arl.psu.edu
X-MS-Exchange-Organization-SCL: 1
Subject: [External]SES domain test from alerts@aws.arl.psu.edu
```

The `[External]` subject prefix was added by ARL mail flow, not by SES.

Result: SPF, DKIM, and DMARC pass for `aws.arl.psu.edu`, and the envelope sender is on `bounce.aws.arl.psu.edu`. The DMARC policy is `p=none`, so DMARC is reporting only and does not enforce.
