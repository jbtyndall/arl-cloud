# IT-232569: Amazon EC2 Instance Retirement

Last updated: 2026-12-03

| Field | Value |
|---|---|
| Ticket | [IT-232569](https://help.arl.psu.edu/browse/IT-232569) |
| Requester | William Laplante (wxl5213) |
| Opened | 2026-12-03 |
| Platform | AWS commercial (account 593010249219, us-east-1) |
| Status | Draft. Reply not sent. Deadline: AWS stops the instance after 2026-12-10 00:05 UTC |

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

**1. "Amazon EC2 Instance Retirement" (the urgent one).** This is not about Windows. AWS detected failing hardware under instance i-0a9098451367a29af. If you do nothing, AWS will **stop** the instance after 2026-12-10 00:05 UTC (that is 7:05 PM Eastern on December 9). Stopped is not terminated. You can start it again afterward, and your disks (EBS volumes) are kept. Because the hardware is degrading, the instance could get slow or become unreachable before then, so I would not wait.

What to do before December 9:
- Make a backup of the instance first (an image of the instance, which includes its disks). I can do this for you, or walk you through it.
- Then stop and start the instance yourself. This moves it to healthy hardware and clears the warning. A reboot is not enough. It has to be a stop and a start.
- One thing that can bite you: anything stored on "instance store" (temporary) drives is erased on a stop. EBS drives are kept. Check whether the instance has any temporary drives and copy off anything you care about. If you aren't sure, tell me and I'll check.
- The instance's public IP address may change after a stop and start unless it has an Elastic IP. The private address stays the same.

**2. "End of Support Notice for Windows Server 2016" (not urgent, but real).** Microsoft ends security updates for Windows Server 2016 on January 12, 2027. AWS says there is no impact to existing instances. Your instance keeps running after that date, but it will no longer get security patches. A development box on an unpatched OS is a risk, and ARL has security requirements that this will not meet, so plan to upgrade it. After that date AWS also stops offering new Windows Server 2016 images, so that is the reason to move now.

**3. "Update Windows Server 2016 WorkSpaces Applications" (probably not you).** This one is about Amazon WorkSpaces Applications (formerly AppStream) image builders and fleets. If you are not using that service, ignore it. If you are, tell me.

**Moving to a newer Windows Server.** It is possible, and the safe way is to never touch the original until the new one works:
1. Back up the instance (step 1 above). This is your safety net for the 10 years of work.
2. Make a test copy of the instance from that backup.
3. Run the upgrade on the copy, not the original. Windows Server 2016 can be upgraded in place, one version at a time (2016 to 2019 to 2022). AWS publishes a guide for this. Old software and drivers are what usually break, so check your tools and your drone simulation work on the copy.
4. If the copy works, switch over to it. If it does not, you still have the original.

The alternative is to build a fresh Windows Server 2022 or 2025 instance and move your files and tools over. That is cleaner but more work, since you have to reinstall everything. With 10 years of accumulated setup, I would try the copy-and-upgrade first.

I'm happy to do the backup and the stop and start for you, or sit down with you and do it together. Which would you prefer? Please let me know soon so we finish before December 9.

Thanks,
John

## What the reply is based on

- The three AWS Health emails supplied with the ticket:
  - EC2 Instance Retirement (`AWS_EC2_PERSISTENT_INSTANCE_RETIREMENT_SCHEDULED`): instance i-0a9098451367a29af, hardware degradation, instance stopped after 2026-12-10 00:05 UTC, can be started again afterward, instance-store data lost on stop, stop and start recommended to move to a new host.
  - End of Support Notice for Windows Server 2016 (`AWS_EC2_PLANNED_LIFECYCLE_EVENT`): Microsoft EOS 2027-01-12, AWS-provided Server 2016 AMIs unavailable after that date, no impact to existing instances or custom AMIs, in-place upgrade or migration recommended.
  - WorkSpaces Applications Windows Server 2016 notice (`AWS_WORKSPACES_PLANNED_LIFECYCLE_EVENT`): applies only to WorkSpaces Applications image builders, images, and fleets.
- Shared responsibility (project technical contacts patch and back up what is in their account): `aws/docs/getting-started.md`, as used in IT-232444.
- Not checked: the account itself (the `.msg` files were read as text only). 593010249219 does not appear in the repo docs, and the `arlpsu-commercial` SSO token would not authenticate on 2026-12-03, so I did not confirm the account name, the instance's volumes, whether it has instance-store drives, or whether it has an Elastic IP. I also did not verify the AWS in-place upgrade guide or the 2016 to 2019 to 2022 upgrade path against current documentation.

## Open items

- Confirm the account: look up 593010249219 in the commercial organization (name, owner, linked to ARL-MMO-SEALChallenge) and record it here. Needs `! aws sso login --profile arlpsu-commercial` to work first.
- Inspect instance i-0a9098451367a29af: volume types, any instance-store volumes, Elastic IP, current status checks, and whether a backup exists.
- Decide who takes the backup and does the stop and start (John or the requester). Do both before 2026-12-09.
- Verify the in-place upgrade steps against AWS and Microsoft documentation before sending specific instructions.
- Ask whether the requester uses WorkSpaces Applications.
- After the stop and start, check the retirement event cleared in AWS Health.
- Consider an Outlook reminder for 2026-12-09 and 2027-01-12 (Server 2016 end of support).
- Check whether other instances in the account are on Windows Server 2016.
