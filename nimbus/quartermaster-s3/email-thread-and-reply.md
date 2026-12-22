# Quartermaster email thread and reply

Last updated: 2026-12-18

Internal file. The thread summary and analysis are for ARL. Only the text under "Reply to send" goes out.

## Thread so far

| Date | From | Summary |
|---|---|---|
| 2026-12-16 | Paul Singerman to Eric Hunt (Quartermaster) | Paul will get "our ARN" and try to set up a call on 12/17 between 2 and 4 with the GovCloud IT person. |
| 2026-12-17 | Eric | Confirms. Has intermittent email access. If they don't connect, he asks for a few times that work, "or send me the account information and I will work on it." |
| 2026-12-17 | Paul to Eric and John | Introduces John. The goal is to give Nimbus read access to Eric's S3 bucket in commercial AWS. Paul will file a ticket for firewall exceptions and assumes he is missing information, such as "what IP address to whitelist". |

## Where the thread is off

1. **Eric expects an ARN or account ID, and he plans to grant access himself.** That would be a bucket policy naming a Nimbus account or role. AWS documents that you cannot create a role to delegate access between a GovCloud account and a standard AWS account, and that a GovCloud bucket cannot be directly copied to or from another Region. Eric has to issue credentials, and Nimbus uses them.
2. **Paul expects Eric to supply an IP address for the firewall ticket.** The firewall exception is outbound from Nimbus, and it should be by hostname because S3 addresses change. Eric needs to supply a bucket name and region, which give the hostname. The only IP in play is ours, and only if Eric restricts his bucket by source IP.
3. **Neither of them has chosen an access method.** That depends on how many files and how big.
4. **The firewall will block this today.** A sandbox host on the same network path got a TCP connection to commercial S3 and then a reset after the TLS Client Hello. See `poc-results.md`.

## Reply to send

Paste the architecture diagram (`quartermaster-s3-architecture.png`) where `[diagram]` appears.

Subject: Re: Nimbus read access to Quartermaster S3 bucket

Hi Eric and Paul,

Thanks for the intro, Paul. This is very doable, and I'm happy to help get it working.

One thing worth knowing up front. Nimbus runs in AWS GovCloud (US), and Eric's bucket is in commercial AWS. Those are separate AWS partitions, and AWS doesn't allow access to be delegated between the two. So Eric, you don't need to wait on an account ID or ARN from us, because it wouldn't help in your bucket policy. Instead, you issue the access, and Nimbus uses it to pull the data over the internet into a Nimbus bucket. The diagram shows the flow.

[diagram]

There are a few good ways to issue that access. The right one depends on the data:

- **A few large archives, one time:** pre-signed URLs. You generate one URL per file with an IAM user's keys, and each can last up to 7 days. We download them with curl. A SHA-256 checksum for each file would let us verify the download.
- **Many files, or data that keeps changing:** a read-only IAM user. Create a dedicated user with the policy below, create one access key, and share it with us securely (not by email or Teams). We store it securely and rotate it, and you can delete the user when we're done.
- **If long-lived keys are a concern on your side:** IAM Roles Anywhere gives us temporary credentials from a certificate. It's more setup for both of us, so I'd only suggest it if the IAM user doesn't work for you.

Here's the policy for the IAM user. Swap in your bucket name:

```
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["s3:GetObject","s3:ListBucket"],"Resource":["arn:aws:s3:::<bucket-name>","arn:aws:s3:::<bucket-name>/*"]}]}
```

To pick the right option and get started, Eric, could you send me:

1. The bucket name, region, and the prefix (folder) we'd read from.
2. Roughly how many files and how much data, and whether it's one-time or ongoing.
3. Whether the bucket uses SSE-KMS encryption. If it does, the user will also need decrypt permission on that key.
4. Whether the bucket restricts access by source IP or VPC endpoint. If it does, I'll get you the public address our traffic comes from.

Paul, for your firewall ticket, you don't need an IP address from Eric. The exception is for outbound HTTPS (port 443) from Nimbus to his S3 hostname, which looks like `<bucket-name>.s3.<region>.amazonaws.com`. We ask for it by hostname because S3 addresses change. Once Eric sends the bucket name and region, you'll have what you need. I tested from a host on our network, and the firewall currently blocks that connection, so the exception will need to go in before anything can flow.

Eric, I know your email access is spotty right now. I'm free [times] if a quick call is easier, or we can work through this over email. Either way, I'm glad to look over the policy or the URLs before you send anything.

John
