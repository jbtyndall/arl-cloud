# IT-232569: Amazon EC2 Instance Retirement

Last updated: 2026-12-03

| Field | Value |
|---|---|
| Ticket | [IT-232569](https://help.arl.psu.edu/browse/IT-232569) |
| Requester | William Laplante (wxl5213) |
| Opened | 2026-12-03 |
| Platform | AWS commercial (ARL-MMO-SEALChallenge, account 593010249219, us-east-1) |
| Status | Waiting on requester. Reply sent 2026-12-03. Instance is already stopped. Retirement event date: 2026-12-10 00:05 UTC |

## Request

> I am a grad student currently working on the biannual DTRA IIRM Virtual drone competition on ARL-MMO-SEALChallenge-Commercial. I was recently forwarded several emails related to the EC2 instance I have been using for development. Due to the instance being 10 years old (Windows Server 2016), AWS will soon be suspending support.
>
> I'm here to ask two things:
>
> Confirmation that the emails are only suspending support and advising rebooting the instance, and aren't a notice that AWS will be terminating the EC2 instance. Though I am doubtful of this, it would be nice to have firm confirmation that I am reading everything correctly and won't boot everything up in a couple weeks to find 10 years of work gone.
>
> Instructions and advice on copying and/or migrating the instance to a newer Windows Server operating system. I am uncertain what steps this would entail, or if it is even possible without causing severe errors.

Attachments (three AWS Health notification emails for account 593010249219, stored beside this file):

- `aws-health-ec2-instance-retirement.msg`
- `aws-health-windows-2016-end-of-support.msg`
- `aws-health-workspaces-applications-windows-2016.msg`

## Reply sent (2026-12-03)

Hey William Laplante,

No, AWS won't delete your instance or your work. Here's what the three emails mean:

**Amazon EC2 Instance Retirement:** This is the more urgent one. The physical server under your instance is failing. AWS will turn off the instance (not delete it) on the evening of December 9. When it turns back on, it will automatically move to a new healthy server.

I checked the account, and the instance (Dev_2_WS2016NVGaming) is already turned off. Your two disks are intact, and the instance keeps its public IP address.

The latest backup is from July 28. The best time to take a backup is while the instance is turned off, so I suggest taking one before turning it on.

**End of Support for Windows Server 2016:** This is separate and related to the operating system. Microsoft will stop sending security updates for this version on January 12, 2027. The instance will keep working after that date, but it won't get security patches. I recommend moving it to a newer Windows Server version, especially since it has a public IP address. This is a separate project from the first one.

**WorkSpaces Applications:** This is a third project, and it applies to your account too. The image builders, images, and fleets are all on Windows Server 2016 as well. They will keep working after January 12, but AWS won't let you create new ones from the 2016 base image. You'll need to rebuild the ones you still need on a newer Windows Server.

**Moving the Dev_2_WS2016NVGaming instance to a newer Windows Server:** Your Windows Server 2016 images appear to have been built from an NVIDIA Gaming PC image, and I couldn't find a current version of it. I suggest NVIDIA's RTX Virtual Workstation image for Windows Server 2025 instead.

That image doesn't support g4dn.2xlarge, which is two generations back. Two similar-sized options (8 vCPUs, 32 GB RAM, 24 GB GPU memory) are available:

- **g6.2xlarge (NVIDIA L4):** the direct successor to your g4dn's T4. About $0.23/hr (30%) more than the g4dn.
- **g5.2xlarge (NVIDIA A10G):** about $0.25/hr more than the g6, but with double the GPU memory bandwidth (600 GB/s vs. 300 GB/s).

Which one you need depends on your workload. Unless you know up front that it's heavily memory-bandwidth-bound, I'd start with the g6.2xlarge and see how it performs.

**What I can do for you, if you're open to it:**

1. Make a fresh backup of the Dev_2_WS2016NVGaming instance and then start it. This will take care of the first email, and everything will be intact.
2. Build a new Windows Server 2025 instance on a g6.2xlarge or g5.2xlarge (whichever you pick) and attach your second drive from the backup. You'd re-install your tools on it. If you have trouble re-installing or missing files on the C:\ drive, let me know and we can figure it out.
3. Once you've tested the new instance and confirmed it works, I'd turn off the 2016 instance and move its public IP to the new one. Then I'd recommend deleting the 2016 instance after one more backup. A turned-off instance still costs money for its disks and IP address. You can also keep it if you want to refer back to it quickly.
4. Look at the WorkSpaces fleets and prepare updated Image Builders.

Let me know, and I'm happy to get started on #1. If you'd rather do it yourself, that's fine too. I would just recommend taking the backup before you turn the instance on.

## What the reply is based on

- The three AWS Health emails supplied with the ticket:
  - EC2 Instance Retirement (`AWS_EC2_PERSISTENT_INSTANCE_RETIREMENT_SCHEDULED`): instance i-0a9098451367a29af, hardware degradation, instance stopped after 2026-12-10 00:05 UTC, can be started again afterward, instance-store data lost on stop, stop and start recommended to move to a new host.
  - End of Support Notice for Windows Server 2016 (`AWS_EC2_PLANNED_LIFECYCLE_EVENT`): Microsoft EOS 2027-01-12, AWS-provided Server 2016 AMIs unavailable after that date, no impact to existing instances or custom AMIs, in-place upgrade or migration recommended.
  - WorkSpaces Applications Windows Server 2016 notice (`AWS_WORKSPACES_PLANNED_LIFECYCLE_EVENT`): applies only to WorkSpaces Applications image builders, images, and fleets.
- Shared responsibility (project technical contacts patch and back up what is in their account): `aws/docs/getting-started.md`, as used in IT-232444.
- Live account checks on 2026-12-03, read-only, with profile `mmo-sealchallenge-commercial` (account 593010249219, `ARL-MMO-SEALChallenge`, ACTIVE, created in the organization, root email `aws+ARL-MMO-SEALChallenge@arl.psu.edu`):
  - `i-0a9098451367a29af` is `Dev_2_WS2016NVGaming`, g4dn.2xlarge, Windows, state `stopped`, last launched 2026-10-09, with a pending `instance-stop` event not before 2026-12-10T00:05:00Z.
  - Two EBS volumes, both encrypted gp2: `vol-0d2b74665898bd0ef` (200 GB, `/dev/sda1`) and `vol-05de558e471f129ce` (150 GB, `xvdf`).
  - Elastic IP 34.194.91.82 is associated with the instance.
  - Self-owned images include `Dev_2_July_2026_Backup` (2026-07-28) and `Dev_2_March_11_Backup_Image` (2026-03-11). The account has 14 snapshots. I did not check which volumes those images contain.
  - Seven other instances exist, all stopped, mostly Windows Server 2016 era (names include `Dev_1_WS2016NVGaming`, `Defunct_Dev_2_WS2016NVGaming`, and a NICE DCV session manager broker and host).
- Not checked: whether the instance-store drive on this instance type held anything, the contents of the backup images, or the AWS in-place upgrade guide and the 2016 to 2019 to 2022 upgrade path against current documentation. The `.msg` files were read as text only.

## Open items

- Wait for the requester to reply. If he says go ahead (or the deadline gets close with no answer, John decides), John takes a fresh backup of `i-0a9098451367a29af` and starts the instance, before 2026-12-09. The requester does not touch AWS. Nothing in the account has been changed yet.
- After the backup, record its image ID here and add a removal step to the cleanup list once the upgrade is done.
- Confirm with AWS documentation that starting an already-stopped instance clears the retirement event. Check AWS Health after the start.
- Find out who else uses the other seven instances, and whether the stopped Windows Server 2016 ones need upgrading or deleting (cleanup rule).
- The account does use WorkSpaces Applications (checked 2026-12-03): 5 image builders and 9 or more private images on Windows Server 2016, and 7 fleets (all stopped, including `IIRM_challenge_fleet` and `IIRM_Practice_Fleet`). Those need their own migration to a newer base image before the competition work resumes. This is separate from the EC2 instance. The Server 2016 base images stop being available on 2027-01-12.
- The instance's AMIs carry AWS Marketplace product code `7abprybbcr7r9q5cxwnflv2kt`, probably the NVIDIA RTX Virtual Workstation Windows Server 2016 image. Not verified. A plain Amazon STIG image will not include that NVIDIA driver, so the upgrade plan has to cover GPU drivers.
- Marketplace subscriptions in the account (console, 2026-12-03): NVIDIA Gaming PC - Windows Server 2016 (NVIDIA, 2021-04-13), NVIDIA RTX Virtual Workstation for Windows Server 2016, Windows Server 2019, and Ubuntu 18.04 (Ingram Micro, March and April 2021). The requester's images are named `WS2016NVGaming`, so he probably used NVIDIA Gaming PC. The product code `7abprybbcr7r9q5cxwnflv2kt` is not tied to a product. Marketplace spend was $0 from June through November 2026. John found a current NVIDIA listing, "NVIDIA RTX Virtual Workstation - WinServer 2022" (NVIDIA), which is not subscribed yet. Pricing check (2026-12-03, from an AWS assistant summary of the listing, not read by me): $0 per hour software rate on g4dn.xlarge, g5.2xlarge, g6.2xlarge, and g6e.2xlarge. The g4dn.2xlarge rate is not confirmed. Check the listing's rate table before anyone subscribes. EC2 launch wizard (John, 2026-12-03): g4dn.2xlarge was not offered for the 2022 image. g5.2xlarge and g6.2xlarge were. A Windows Server 2025 NVIDIA RTX vWS image also exists (`vgpu21.1-nv-windows-server-2025-vWS-621.40`, ami-08ae8145990d39fe0, created 2026-11-24). The vendor recommends g5.16xlarge or larger for the best experience, which is likely generic guidance. Unknown: whether NVIDIA Gaming PC still has a newer version, and whether AirSim and Unreal behave the same on the RTX vWS driver as on the gaming driver.
- Latest Amazon STIG images seen 2026-12-03 (us-east-1): `Windows_Server-2022-English-STIG-Full-2026.11.19` (ami-0786f5d056f2c420c) and `Windows_Server-2025-English-STIG-Full-2026.11.19` (ami-0a2dda9c10f5193c0). The instance was built from the requester's own images (`Dev2_rescue_3_6_23`, 2023, from `AirsimDev_WS2016NVGaming`, 2021), not a STIG image.
- Consider an Outlook reminder for 2026-12-09 and 2027-01-12 (Server 2016 end of support).
