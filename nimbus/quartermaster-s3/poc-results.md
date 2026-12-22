# POC: GovCloud account reading a commercial S3 bucket

Last updated: 2026-12-18

## Goal

Show that a GovCloud account can read a whole commercial bucket using only credentials the commercial side issues, and that no ARL or GovCloud ARN is needed on the commercial side.

## Setup

| Side | Account | Resources |
|---|---|---|
| Commercial (stand-in for Quartermaster) | John Tyndall's personal AWS account, us-east-1 | Bucket `arl-poc-xpartition-jbt8` with three dummy text files (`goodbye.txt`, `poc/hello.txt`, `sub/yellow.txt`). IAM user `arl-poc-xpartition-reader` with an inline policy allowing `s3:GetObject` and `s3:ListBucket` on that bucket only, and one access key. Block Public Access on, default encryption. |
| GovCloud (stand-in for Nimbus) | `arl-its-sandbox-govcloud` (882729674333), us-gov-west-1 | Bucket `arl-poc-xpartition-landing` with Block Public Access on. The pull ran from CloudShell with a named profile `poc-reader` holding the reader user's key. |

The personal account's CloudShell would not start ("account verification is in progress"), so the commercial side was built in the console. The GovCloud tests ran in CloudShell.

## Results

| Test | Result |
|---|---|
| `aws s3 sync s3://arl-poc-xpartition-jbt8 ./poc-pull --profile poc-reader --region us-east-1` | Passed. All three files downloaded. |
| `aws s3 cp ./poc-pull s3://arl-poc-xpartition-landing --recursive --region us-gov-west-1` using the sandbox's own credentials | Passed. All three files uploaded. |
| `aws s3 cp` of a file into the commercial bucket using the reader profile | `AccessDenied` on `s3:PutObject`, as expected. The user has no identity policy that allows writes. |

## Not tested

- Pre-signed URLs. Skipped on purpose.
- IAM Roles Anywhere.
- SSE-KMS on the commercial bucket. The reader user would also need `kms:Decrypt`.
- Success through the production network path. CloudShell uses AWS egress, so the sandbox pull skipped the ARL firewall. A later test from an ITS-routed instance was blocked (see the network section).
- Nimbus SCPs. The sandbox did not block anything, but Nimbus is a different account.

## Nimbus network path (internal, do not share outside ARL)

Checked read-only on 2026-12-18 with the `gids-nimbus-govcloud` profile in us-gov-west-1.

- The Nimbus VPC (`vpc-0660f5cd346717899`, `10.251.81.0/24`, plus `10.251.84.0/24`) has no internet gateway and no NAT gateway.
- Its default route goes to `tgw-09af6fe19682dc2ec` (`its-usgw1-prod-tgw`), owned by the ARL-ITS account (890884507059). Internet-bound traffic leaves through the ITS hub, which is where the firewall sits. I did not trace the transit gateway route tables to the firewall.
- The Nimbus S3 gateway endpoint covers GovCloud S3 only, so commercial S3 traffic does not use it.
- NETM must allow outbound HTTPS (443) from Nimbus to the S3 endpoint, by hostname (S3 addresses change). If Quartermaster restricts by source IP, NETM supplies the firewall's public address. Paul Singerman files that ticket.
- CloudShell does not run inside the Nimbus VPC, so it does not exercise this path.
- Tested the real path on 2026-12-18 from `jbt-test1` (`i-02dc6751574ffdb44`, `10.251.64.246`) in `its-sandbox-vpc`. That VPC uses the same ITS transit gateway default route as Nimbus. Not done from the Nimbus VPC itself.
  - `aws s3 ls` against the commercial test bucket failed with "Connection was closed before we received a valid response".
  - `curl -sv https://s3.us-east-1.amazonaws.com` resolved the name and connected over TCP to `52.217.194.208:443`, sent the TLS Client Hello, then got `Connection reset by peer`.
  - Conclusion: the traffic routes correctly, and the ITS firewall resets it after reading the destination name. An egress exception for HTTPS to commercial S3 is needed. SSM to GovCloud endpoints works from the same subnet, so some HTTPS egress is allowed.
  - Whether it is a deny rule or TLS inspection is not yet known. The firewall log for that session would show it.

## Notes

- The reader user's secret key appeared in a screenshot shared in the working session. Treat that key as burned. It is read-only on dummy data and is deleted in the cleanup below.
- A second access key on the reader user was started in the console and canceled. The user has one key.

## Cleanup

| Item | Status |
|---|---|
| Sandbox bucket `arl-poc-xpartition-landing` | Emptied and deleted 2026-12-18. A `head-bucket` check returned 404. |
| CloudShell profile `poc-reader` and the `poc-pull` folder (sandbox account) | Open. Remove with `rm -rf ./poc-pull ~/.aws` in CloudShell. |
| Reader user's access key (personal account) | Open. Delete first. |
| IAM user `arl-poc-xpartition-reader` (personal account) | Open. Delete after the key. |
| Bucket `arl-poc-xpartition-jbt8` (personal account) | Open. Empty, then delete. |
