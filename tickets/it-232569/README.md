# IT-232569: Amazon EC2 Instance Retirement

Last updated: 2026-12-03

| Field | Value |
|---|---|
| Ticket | [IT-232569](https://help.arl.psu.edu/browse/IT-232569) |
| Requester | William Laplante (wxl5213) |
| Opened | 2026-12-03 |
| Platform | AWS commercial (ARL-MMO-SEALChallenge, account 593010249219, us-east-1) |
| Status | Draft. Reply not sent. Instance is already stopped. Retirement event date: 2026-12-10 00:05 UTC |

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

## Draft reply

Hi William,

Short answer: nothing is being terminated. But two of the three emails are about different things, and one of them has a deadline.

**1. "Amazon EC2 Instance Retirement" (the urgent one).** This is not about Windows. AWS detected failing hardware under instance i-0a9098451367a29af. AWS will **stop** the instance after 2026-12-10 00:05 UTC (that is 7:05 PM Eastern on December 9). Stopped is not terminated. You can start it again afterward, and your disks are kept. I checked the account and the instance (Dev_2_WS2016NVGaming) is already stopped right now. Your two disks (200 GB system drive and 150 GB second drive) are intact and encrypted, and the instance has an Elastic IP, so its public address will not change when it starts again. The only thing a stop erases is the temporary local drive that some instance types have. That already happened when it was stopped, and it is not where your work should live.

The newest backup image of this instance is from July 28, 2026 (Dev_2_July_2026_Backup). Anything you did since then is not backed up.

What to do before December 9:
- Make a fresh backup first (an image of the instance, which includes its disks). I can do this now while it is stopped, which is the safest time to do it.
- Then start the instance. Starting it from a stopped state moves it to healthy hardware and clears the warning. After that you can use it normally.

**2. "End of Support Notice for Windows Server 2016" (not urgent, but real).** Microsoft ends security updates for Windows Server 2016 on January 12, 2027. AWS says there is no impact to existing instances. Your instance keeps running after that date, but it will no longer get security patches. A development box on an unpatched OS is a risk, and ARL has security requirements that this will not meet, so plan to upgrade it. After that date AWS also stops offering new Windows Server 2016 images, so that is the reason to move now.

**3. "Update Windows Server 2016 WorkSpaces Applications" (probably not you).** This one is about Amazon WorkSpaces Applications (formerly AppStream) image builders and fleets. If you are not using that service, ignore it. If you are, tell me.

**Moving to a newer Windows Server.** It is possible, and the safe way is to never touch the original until the new one works:
1. Back up the instance (step 1 above). This is your safety net for the 10 years of work.
2. Make a test copy of the instance from that backup.
3. Run the upgrade on the copy, not the original. Windows Server 2016 can be upgraded in place, one version at a time (2016 to 2019 to 2022). AWS publishes a guide for this. Old software and drivers are what usually break, so check your tools and your drone simulation work on the copy.
4. If the copy works, switch over to it. If it does not, you still have the original.

The alternative is to build a fresh Windows Server 2022 or 2025 instance and move your files and tools over. That is cleaner but more work, since you have to reinstall everything. With 10 years of accumulated setup, I would try the copy-and-upgrade first.

I'm happy to do the backup and start the instance for you, or sit down with you and do it together. Which would you prefer? Please let me know soon so we finish before December 9.

Thanks,
John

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

- Decide who takes a fresh backup of `i-0a9098451367a29af` (John or the requester), then starts the instance. Do both before 2026-12-09. The instance is stopped now, so a backup is consistent.
- Confirm with AWS documentation that starting an already-stopped instance clears the retirement event. Check AWS Health after the start.
- Find out who else uses the other seven instances, and whether the stopped Windows Server 2016 ones need upgrading or deleting (cleanup rule).
- Verify the in-place upgrade steps against AWS and Microsoft documentation before sending specific instructions.
- Ask whether the requester uses WorkSpaces Applications.
- Consider an Outlook reminder for 2026-12-09 and 2027-01-12 (Server 2016 end of support).
