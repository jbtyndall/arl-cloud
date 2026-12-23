# Firewall Monitoring

Last updated: 2026-12-11

Detects a hung or disconnected Palo Alto VM-Series firewall in the ARL-ITS account (890884507059, us-gov-west-1) and emails an alert through SES. Built after the 2026-11-26 incident, where FW2 was dead for about 28 hours and FW1 hung with no peer, and nothing alerted. See `aws/govcloud/docs/networking/troubleshooting-palo-alto-vm-series-ha.md`.

**Recipients:** `jbt8@arl.psu.edu` and `jbt8@psu.edu`, sent from `alerts@aws.arl.psu.edu` as HTML with a plain-text fallback (changed 2026-12-08). Each email has a colored state bar, the alarm name, the transition and time (Eastern), and one SUMMARY section. Text between `**double asterisks**` in an alarm description is shown in bold, so the CloudWatch console shows the asterisks literally. Recovery emails say "Back to normal." The emails carry no runbook paths or CLI commands, because recipients cannot see the repo.

**Status:** Deployed 2026-11-27 as stack `arl-monitoring-firewall` (naming convention: `arl-monitoring-<topic>`). Probe reaches both firewalls, python3.12 runs in GovCloud, and SES delivered alert emails from the sandbox. Forced-alarm test sent to both recipients. A real firewall failure has not yet exercised the alarms.

This stack is the reference implementation for `docs/monitoring-standards.md`.

## What it checks

EC2 status checks do not prove PAN-OS is healthy. FW2 showed "ok" in EC2 while its management plane was dead. So there are four independent signals.

| Alarm | Signal | Fires when |
| --- | --- | --- |
| `its-fw1-instance-status-failed`, `its-fw2-instance-status-failed` | EC2 `StatusCheckFailed_Instance` | Failing for 5 consecutive minutes |
| `its-fw1-management-unreachable`, `its-fw2-management-unreachable` | Probe Lambda TCP 443 connect to the management IP, from the its-mgmt-vpc, every minute | Failed or missing for 5 consecutive minutes |
| `its-fw1-panorama-contact-lost`, `its-fw2-panorama-contact-lost` | Flow log records from the firewall management IP to Panorama (10.254.254.50) | None for 30 minutes (healthy firewalls talk to Panorama about every 15 minutes) |
| `its-security-tgw-traffic-dropped` | TGW `BytesIn` for the Security VPC attachment | Below 10 MiB per 5 minutes for 15 minutes (normal is several GB per hour) |

Missing data counts as a failure for every alarm except the EC2 status checks. A dead monitor therefore alarms instead of staying silent.

Alarms send on both ALARM and OK. CloudWatch only notifies on state changes, so there is no repeat spam during a long outage.

## Auto-remediation

A fourth Lambda (`its-firewall-monitor-remediator`) listens on the same SNS topic and can stop and start a hung firewall. It was deployed 2026-11-27 in `dry-run` mode, where it emails what it would have done and changes nothing. Dry-run emails were confirmed received on 2026-12-02 (`its-fw2-management-unreachable` evaluated as `would-restart` on the standby). John set the mode to `enabled` the same day, so it now restarts a hung firewall on its own.

| Alarm | Action |
| --- | --- |
| `its-fw1/2-instance-status-failed` | Stop and start that firewall, active or standby |
| `its-fw1/2-management-unreachable` | Stop and start only if it is the standby (2 ENIs). If it is the active firewall (3 or more ENIs), email only and let a person decide |
| Panorama contact lost, TGW traffic dropped | No action, alert only |

Guards, all checked on every run:

- **Mode switch.** SSM parameter `/arl-monitoring/firewall/auto-restart` is `enabled`, `dry-run`, or `disabled`. Anything else is treated as disabled.
- **One at a time.** Skips if the other firewall is pending, stopping, stopped, or shutting down.
- **Loop protection.** Skips if the instance launched less than 60 minutes ago. A stop and start resets the launch time, so no database is needed.
- **No retries.** Lambda retries are off, so a failure cannot trigger a second restart.
- **Scoped IAM.** Stop and start are allowed only on the two firewall instance ARNs.

Every action, dry run, and failure sends an email. A failed restart emails the command to start the instance by hand.

Change the mode. Run this in **PowerShell**. Git Bash rewrites the leading `/` in the parameter name and the command fails with `ParameterNotFound` (in Git Bash, prefix it with `MSYS_NO_PATHCONV=1`):

```
aws ssm put-parameter --profile arl-its-govcloud --region us-gov-west-1 --name /arl-monitoring/firewall/auto-restart --type String --overwrite --value enabled
```

Use `dry-run` or `disabled` as the value to turn it back down. The template sets the parameter to `enabled` only when it is created or when the template value changes, so a normal redeploy does not reset a mode set by hand.

Limits:

- It does not fix the cause. Someone with firewall access still needs to find out why it hung.
- It can hide that HA failover is unproven. A restarted active firewall may come back before the standby ever takes over.
- A restart takes the firewall's traffic down for several minutes if it is the active one. That is still better than a 15 hour outage.
- The stop waits up to about 12 minutes. If it times out, the instance is left stopping or stopped and the failure email says how to start it.
- First real run was 2026-12-10 and it failed. See "Incident: 2026-12-10" below. The fix is deployed but has not been exercised by a real alarm.

Rollout: the mode is `enabled` as of 2026-12-02. The template default is `enabled`. The 2026-12-10 deploy brought CloudFormation in line with it (parameter version 3, still `enabled`). A forced alarm in `enabled` mode will really restart the firewall if the guards pass.

### Incident: 2026-12-10 restart left FW1 stopped

At 04:10 ET `its-fw1-management-unreachable` fired on the standby FW1 and the remediator stopped it. At 04:14 it called `StartInstances`, which succeeded, but EC2 then returned the instance to `stopped` with `Client.InvalidKMSKey`. The cause was `AccessDenied` on `kms:CreateGrant` for the firewall EBS key, because the remediator role did not have it. The remediator logged the start as successful and emailed "restarted" without checking the result. FW1 stayed down until it was started by hand at about 06:50 ET. FW2 carried all traffic alone in the meantime.

Fixed 2026-12-10:

- The remediator role has `kms:DescribeKey` and `kms:CreateGrant` on the firewall key (`FirewallKmsKeyArn` parameter). `CreateGrant` requires `kms:GrantIsForAWSResource`, so only AWS services can use it.
- After the start, the remediator polls up to 2 minutes for `running`. If the instance returns to `stopped` or never reaches `running`, it sends the AUTO-RESTART FAILED email (which includes the EC2 state reason) and raises.

Why FW1's management plane hung at 04:10 is not determined. A firewall hang is still the underlying problem.

### Incident: 2026-12-11 false AUTO-RESTART FAILED email for FW2

At 23:46 UTC `its-fw2-management-unreachable` fired on the standby FW2 and the remediator stopped it. At 23:51:03 UTC it called `StartInstances`. The first status poll ran in the same second, and EC2 still reported `stopped` with the reason from our own stop (`Client.UserInitiatedShutdown`). The check from 2026-12-10 treated any state other than `pending` as a failed start, so it sent AUTO-RESTART FAILED and raised. FW2 was in fact `running` with status checks `ok` and `ok` right after.

Fixed 2026-12-11: a `stopped` read with reason code `Client.UserInitiatedShutdown` keeps polling. A real revert (for example `Client.InvalidKMSKey`) still fails at once, and a stale read that never clears fails after the 2 minute limit. Two unit tests cover it. Deployed 2026-12-11 as `CT-GlobalAdmin` (STAK generated through the Kion API, `POST /v3/temporary-credentials/cloud-access-role`). Verified: the live Lambda code contains the fix and the mode is still `enabled` (parameter version 3). Not tested against a real restart.

Why FW2's management plane hung is not determined. This is the second management hang in two days (FW1 on 2026-12-10, FW2 on 2026-12-11).

## Restart history

Hangs were happening about every 3 days, not a few a month. From the remediator log, 2026-11-27 to 2026-12-11 (UTC), there were 5 incidents: FW2 on 11-27, 11-30 (management and instance-status 4 minutes apart), 12-02, and 12-11, and FW1 on 12-10. FW2 accounts for 4 of 5. The 11-27 to 12-02 events were dry runs. The log only covers the period since the remediator was deployed.

A sixth incident followed on 2026-12-12: `its-fw1-management-unreachable` at 12:36 UTC, evaluated as a standby restart. It was the first real restart after the stale-read fix. FW1 went `stopped` to `running` in 5 seconds and the normal AUTO-RESTART email was sent.

Traffic correlation (2026-12-12, EC2 `NetworkIn` in 5 minute sums): in the hour before each of the first five hangs, the hung firewall was quiet (34 to 188 MB per 5 minutes, percentile 34 to 47 of its own history). That does not clear or implicate load, because the hung firewall was the standby where the restart reason was read (12-10, 12-11, 12-12), and a standby carries little traffic anyway. The 12-12 NetworkIn query returned no FW1 datapoints for the hour before the hang, so load was not checked for that one.

Evidence that the guest stopped, not AWS (2026-12-12, FW1, alarm 12:36 UTC). The VPC flow log for FW1's management ENI shows FW1 sending about 4,000 packets per minute until 12:30, then 180 at 12:31 and zero from 12:32 to 12:40. Over the same minutes packets kept arriving at the ENI (85 to 100 per minute). Traffic to Panorama, DNS, syslog, and the HA peer all stopped together. Flow resumed at 12:41, right after the remediator started the instance. The first silent minute is 12:31, which matches the alarm needing 5 failed minutes. `StatusCheckFailed_System` (AWS host health) was 0 in the 20 minutes around all six hangs. `StatusCheckFailed_Instance` was 1 for only two of the six (11-30 and 12-11), so EC2 status checks missed the other four. Flow logs do not record ARP, so a kernel that still answers ARP while the management plane is dead would look like this. That is an inference. Limits: the flow log covers the management ENI only, and the flow log group keeps 30 days, so at the time this was written the evidence would have expired around 2027-01-11. The flow log group was raised to 365 days in the template on 2026-12-12 (see Logs kept for the evidence). Until the stack is redeployed, the live group still keeps 30 days.

The `ITS-Firewall` CloudWatch dashboard (in this stack, renamed from `ITS-Firewall-Hangs` on 2026-12-12) has seven widgets, with a default range of 4 weeks:

- **Alarm status:** the state of all nine firewall alarms.
- **Active firewall now:** a number per firewall, 1 for active and 0 for passive.
- **Active or passive over time:** a change is a failover. This is the only record of failovers, and it starts 2026-12-12.
- **Management port answering:** one-minute reachability per firewall. A hang is a gap or a drop to 0, and the width is how long it lasted.
- **Flow records to Panorama:** per 5 minutes. A healthy firewall shows a roughly 15 minute rhythm.
- **Network in:** bytes per 5 minutes per firewall.
- **Hang alarms handled by the auto-restart function:** a daily bar per firewall, fed by two metric filters on the remediator log group (`Fw1AutoRestartAlarms` and `Fw2AutoRestartAlarms` in the `ARL/FirewallMonitor` namespace). The filters only count log lines written after 2026-12-11, so the events above are not on the graph.

CloudWatch keeps metrics for 15 months. The collector publishes `Fw1Active` and `Fw2Active` every minute from the instance's ENI count (three or more is active). If the lookup fails for one firewall, that firewall has no data point for the minute and the graph shows a gap.

Graph axes use a fixed `-0500` offset (EST). The widget titles do not say so. CloudWatch dashboards only accept a fixed offset, not a named zone, so from March to November the graphs are one hour behind Eastern time. The console also has a UTC and Local timezone setting at the top right. Local follows daylight saving, but it is not saved with the dashboard.

A count is one remediator evaluation of an ALARM, including skips and dry runs, so one hang can count twice when two alarms fire. A DynamoDB table was considered and rejected: the remediator already logs every event, the volume is a few rows per week, and a table would add a write path that could interfere with a restart.

## Is it AWS or PAN-OS? (evidence file)

NETM will not open a Palo Alto case until it is shown that the cause is not AWS. This section collects the evidence. The goal is a package for NETM around 2027-01-12.

### Every management port failure, 2026-11-27 to 2026-12-12

Counted on 2026-12-12 from the probe's 1-minute `ManagementReachable` data and the probe log (TCP 443 to the management IP, from the its-mgmt-vpc). There were 12 failure episodes in 15 days, 6 per firewall. Only 5 lasted the 5 minutes needed to reach an alarm. The other 7 lasted 1 to 3 minutes and never alerted. Times are EST. The probe data starts 2026-11-27 12:02 EST, so the 11-27 FW2 instance-status alarm that morning is not in this table.

| Start | Firewall | Minutes | Failed probes by type | Reached alarm |
|---|---|---|---|---|
| 11-28 08:58 | FW1 | 2 | refused 2 | no |
| 11-30 12:30 | FW2 | 37 | timeout 36, refused 1 | yes (dry-run, no automatic restart) |
| 12-02 14:06 | FW1 | 1 | refused 1 | no |
| 12-02 15:55 | FW2 | 146 | timeout 145, refused 1 | yes (dry-run, no automatic restart) |
| 12-04 19:22 | FW1 | 1 | timeout 1 | no |
| 12-06 22:50 | FW2 | 1 | refused 1 | no |
| 12-08 13:25 | FW2 | 2 | timeout 1, refused 1 | no |
| 12-08 13:26 | FW1 | 3 | timeout 1, refused 2 | no |
| 12-09 15:12 | FW2 | 2 | timeout 1, refused 1 | no |
| 12-10 04:05 | FW1 | 182 | timeout 181, refused 1 | yes (restart left it stopped, KMS bug) |
| 12-11 18:41 | FW2 | 12 | timeout 11, refused 1 | yes (auto-restart worked) |
| 12-12 07:31 | FW1 | 12 | timeout 11, refused 1 | yes (auto-restart worked) |

What the table shows:

- **Two kinds of failure.** All five long episodes are almost entirely timeouts: nothing answered on the management IP. The short ones are mostly "connection refused", which means the firewall's network stack was up and sent a reset, but nothing was listening on port 443. A refusal can only come from the host or something in its path, so those minutes are not AWS dropping packets. A timeout alone does not say where the problem is.
- **12-08 was an HA flap, not two hangs (corrected 2026-12-12 after the CloudTrail check below).** FW1 took the data ENIs from FW2 at 13:25:20 and FW2 took them back at 13:29:56. The earlier guess about a Panorama push for that minute is withdrawn.
- **Outage length.** Unattended (dry-run) outages lasted 37 and 146 minutes. The failed restart on 12-10 lasted 182. The two working auto-restarts (12-11 and 12-12) lasted 12 minutes each as seen by the probe. Those episodes end at the time of the restart in the remediator log, but I matched them by time and did not check anything else that could have cleared them.
- **Hour of day.** The 12 starts are spread from 04:05 to 22:50, with 8 between 12:00 and 19:00. That is too few to read anything into.
- **Limits.** The probe measures the management plane only. It does not show whether data-plane traffic was affected. The "passive unit" and "standby" wording earlier in this document describes the state when the remediator looked, which is after the failover. Before the failover the hung firewall was the active one (see below).

### 2026-12-23 00:51 EST: active FW1 failed and FW2 did not take over (checked 2026-12-23)

- `its-fw1-management-unreachable` went to ALARM at 00:56. `its-fw1-instance-status-failed` went to ALARM at 01:00.
- The remediator stopped FW1 at 01:00:31 and started it at 01:04:52. Both alarms were `OK` at 01:08.
- `Fw1Active` stayed 1 and `Fw2Active` stayed 0. CloudTrail shows no `AttachNetworkInterface` from 23:30 to 02:30.
- Data traffic was affected. The LIONS consumer in the Nimbus VPC sends its traffic through this path. Its S3 reads timed out at 00:51, and its connections to `sqs.us-east-1.amazonaws.com` timed out until 01:07. It ran normally again by 01:13.
- `its-security-tgw-traffic-dropped` was in ALARM from 01:07 to 01:10.
- Limits: the match between the firewall failure and the LIONS timeouts is by time only. The flow logs and PAN-OS logs for this window were not read.

### HA failovers in CloudTrail (checked 2026-12-12)

Every `DetachNetworkInterface` and `AttachNetworkInterface` pair on the firewalls is the surviving firewall taking the two data ENIs from its peer, called by the firewall's own instance role (the VM-Series HA plugin). There were 14 takeovers from 2026-11-26 to 2026-12-12, in a 16 day window. Findings:

- **The hung firewall was the active one.** Before each takeover the losing firewall was carrying 300 to 3,300 MB per 5 minutes and dropped to near zero afterward. The remediator then saw only 2 ENIs on it and treated it as standby. The earlier statement that the hangs happen on the idle unit was wrong. The earlier traffic comparison (the hung unit was quiet in the hour before the alarm) was measured at alarm time, after the failover, so it says nothing about load before the hang.
- **The peer firewall's PAN-OS decided the other one was dead.** Those API calls come from inside the surviving firewall. AWS did not move the ENIs. That fits a hung firewall. It also fits loss of the HA link between the two, so on its own it does not rule out the network. The management probe failing on the loser, mostly with timeouts in the long cases and refusals in the short ones, supports a host problem. It does not prove it.
- **Two kinds of takeover.** The ENI detach-to-attach gap is 8 to 12 seconds for the short blips, and 61 to 62 seconds for all six long events (11-26, 11-30, 12-02 15:55, 12-10, 12-11, 12-12). Reason not known.
- **Not every takeover shows a probe failure.** 12-07 13:53 and 11-26 had a takeover with no management failure on the loser. Both are in the 14.
- **Who ended the long outages.** The 11-30 outage ended with a stop and start by the `OrganizationAccountAccessRole` session `fw2-restart` (13:00 to 13:04 EST). The 12-02 outage ended with a stop and start by `jh.jbt8` (18:14 to 18:19). The 12-10 outage ended with a manual start by `jh.jbt8` at 07:04. The 12-11 and 12-12 outages ended with the remediator. Nothing recovered by itself after a long hang.
- **The restart is what cleared it.** Because PAN-OS was already handing traffic to the peer, a restart of the hung unit has a small effect on traffic. The takeover itself is where traffic is interrupted.

### Earlier AWS Support case 175439550106597

Opened 2025-08-05 from this account as "Networking/firewall Issues" and auto-resolved after 10 days without a reply. It describes the same symptom: the firewall stops sending traffic every few days to a week until a node is rebooted. The case says NETM already had a Palo Alto case that ended with Palo saying it looked like an AWS issue. So this problem is at least 16 months old, and the Palo/AWS back-and-forth has already happened once. Read it with `aws support describe-cases --display-id 175439550106597 --include-communications` and `aws support describe-communications --case-id case-808000717462-muen-2025-b6108be3abdfe632` (profile `arl-its-govcloud`, region `us-gov-west-1`).

What AWS Support said:

- Instance and hardware health were fine. The only `StatusCheckFailed_Instance` in the window was on 2025-07-24 at 16:23 UTC. This agrees with the 2026 data below, where `StatusCheckFailed_System` was never set.
- Both firewalls are m4.xlarge, a previous-generation type rated for 750 Mbps to 1 Gbps. `NetworkIn` for FW1 peaked at 3.57 GB in one minute on 2025-07-30 at 12:59 UTC, and AWS said the ENIs were being packet-shaped many times a day (36 windows listed for one ENI on one day).
- AWS said it could not name the root cause because it cannot see inside third-party software. It recommended a larger instance type and watching the ENA network metrics.

Where that does not hold up:

- AWS wrote that 3.57 GB is "approximately 28.61 Gbps". That divides by one second, but the metric period was 60 seconds. The average over that minute is about 476 Mbps, below the instance's rated bandwidth. Do not quote the 28 Gbps figure. A short burst inside the minute could still be shaped, so this does not rule shaping out. It only removes the headline number.
- Packet shaping drops packets. It does not by itself explain a firewall that stops sending anything for many minutes with its management plane dead (see the flow log result below).
- Nobody has tested a larger instance type, so AWS's theory is unproven in both directions.

Open question for AWS (needs a support case, because only AWS can see it): the ENA allowance counters (`bw_in_allowance_exceeded`, `bw_out_allowance_exceeded`, `pps_allowance_exceeded`, `conntrack_allowance_exceeded`) on all four FW1 and FW2 ENIs in the hours before each hang in the incident table. If the counters are quiet at hang time, the shaping theory is dead. If they are not, that is a finding too.

### ENA network performance metrics (AWS Support's monitoring recommendation)

Not collected, and not collectable from AWS. Checked 2026-12-12: FW1 publishes only `AWS/EC2` metrics, with no `CWAgent` namespace and no allowance counters. The ENA counters (`bw_in_allowance_exceeded`, `bw_out_allowance_exceeded`, `pps_allowance_exceeded`, `conntrack_allowance_exceeded`, `linklocal_allowance_exceeded`) are driver counters inside the guest. AWS documents two ways to read them: `ethtool -S eth0`, or the CloudWatch agent. Both run inside the operating system, and VM-Series is a locked-down PAN-OS appliance, so neither is available and nothing in CloudFormation can change that. The AWS documentation says DPDK-based drivers expose the same counters as extended stats. Whether PAN-OS surfaces them in its CLI is not verified and is a question for Palo Alto. The only current source is AWS Support, who can read the counters on their side (see the open question above).

### Logs kept for the evidence

- The management subnet flow log group `/its/firewall-monitoring/mgmt-subnet-flowlogs` keeps 365 days (`FlowLogRetentionDays`). It was 30 days and holds about 378 MB per month, so a year costs a few cents a month in CloudWatch. This is the log that shows a hung firewall going silent, and the 2026-12-12 hang would have rolled off on about 2027-01-11 at the old setting. The problem is 16 months old, so the same logs also go to an S3 archive (below).

### Log archive (deployed 2026-12-12)

CloudWatch Logs subscription filters send the flow log group and the remediator log group to a Firehose stream (`arl-its-firewall-monitor-archive`). Firehose decompresses the records, writes them gzipped to the bucket `arl-its-firewall-logs-<account ID>` under `logs/<log group>/year=/month=/day=/`, and puts anything it cannot process under `errors/`. The bucket is encrypted (SSE-S3), blocks public access, requires TLS, and has no expiry, versioning, or Object Lock. It is operational logging, not audit evidence. Roles: `ARL-ITS-firewall-firehose-role` and `ARL-ITS-firewall-logs-to-firehose-role`. Because the roles start with `ARL-`, the deploy needs a CT-GlobalAdmin STAK.

Subscription filters only catch new lines. The 30 days already in the flow log group were copied with a one-time `aws logs create-export-task` into the same bucket under `export/flowlogs` on 2026-12-12 (task `f91f1c82-144d-4473-86a7-a52cc319abaf`). The bucket policy allows only the `export/` prefix for CloudWatch exports. The remediator log group was not exported, because its history is in the incident table above.

Not tested until the first deploy: that Firehose accepts the decompression and partitioning settings, and the compressed size per month (my estimate is under 100 MB).

**Deleting the stack leaves the bucket behind on purpose (`DeletionPolicy: Retain`).** To remove it after the stack is deleted, empty it and then delete it (PowerShell, profile `arl-its-govcloud`):

```
aws s3 rm s3://arl-its-firewall-logs-890884507059 --recursive --profile arl-its-govcloud --region us-gov-west-1
```

```
aws s3 rb s3://arl-its-firewall-logs-890884507059 --profile arl-its-govcloud --region us-gov-west-1
```

Check that the archive is no longer needed before running either command. Deleted objects cannot be recovered.

### Active or passive in alert emails

Emails for the per-firewall alarms (`its-fw1-*` and `its-fw2-*`) have a `Role` line that says `Active (carrying traffic)` or `Passive (standby, no traffic through this firewall)`. The notifier reads the instance's ENI count when the email is sent: three or more means active, the same test the remediator uses. It says `Unknown` if the lookup fails and never blocks the email. The role is the state at send time, so a failover caused by the alarm itself may already have moved the ENIs. The egress and Transit Gateway alarms are not about one firewall and have no Role line. The notifier role has `ec2:DescribeInstances` for this.
- Detailed (1 minute) EC2 monitoring is enabled on both firewalls as of 2026-12-12. FW2 had it disabled, so FW1 had 1-minute CPU, network, and status-check metrics and FW2 had 5-minute ones. It is set on the instances directly and is not part of the stack, because the template only takes the instance IDs. If an instance is ever replaced, enable it again with `aws ec2 monitor-instances`. It costs a small per-instance charge for the extra metrics.

## Reviewing what the remediator did

The remediator logs one `Evaluated a firewall alarm` line for every ALARM notification, with the alarm, instance, mode, action (`would-restart`, `restart`, or `skip`), and reason. In `dry-run` it also emails each would-restart. A quiet log means no alarm reached ALARM, not that the monitor is broken. Review these every few days, and check that `Mode=enabled` after any redeploy.

Every evaluation the remediator made (Git Bash or PowerShell):

```
MSYS_NO_PATHCONV=1 aws logs filter-log-events --profile arl-its-govcloud --region us-gov-west-1 --log-group-name /aws/lambda/its-firewall-monitor-remediator --filter-pattern "Evaluated" --query "events[].message" --output text
```

In PowerShell, drop the `MSYS_NO_PATHCONV=1 ` prefix.

Alarm state changes for the last two weeks (CloudWatch keeps about 14 days of alarm history). This shows alarms that flapped even when the remediator skipped them:

```
aws cloudwatch describe-alarm-history --profile arl-its-govcloud --region us-gov-west-1 --history-item-type StateUpdate --max-records 100 --query "AlarmHistoryItems[?contains(AlarmName,'its-')].[Timestamp,AlarmName,HistorySummary]" --output text
```

What to look for before enabling:

- Management alarms flapping, which points to a probe problem and not a firewall problem.
- `its-security-tgw-traffic-dropped` firing overnight when traffic is idle.
- Any `would-restart` on a firewall that was healthy, or any case where the active firewall would have been restarted by a management alarm (the code should skip those).

## Architecture

### Components

| Component | Name | Runs in | Purpose |
| --- | --- | --- | --- |
| EventBridge rule | `its-firewall-monitor-collector-schedule` | n/a | Triggers the collector every minute |
| Lambda (VPC) | `its-firewall-monitor-probe` | its-mgmt-vpc, prod subnets | Opens a TCP 443 connection to each firewall management IP and returns the results |
| Lambda | `its-firewall-monitor-collector` | AWS service network (no VPC) | Invokes the probe and publishes `ManagementReachable` to the `ARL/FirewallMonitor` namespace |
| VPC flow log | `/its/firewall-monitoring/mgmt-subnet-flowlogs` | Security VPC management subnet | Records traffic between each firewall and Panorama. Two metric filters turn it into metrics |
| CloudWatch alarms | `its-fw*-*`, `its-security-tgw-traffic-dropped` | n/a | Seven alarms. All send to the SNS topic on ALARM and OK |
| SNS topic | `its-firewall-alerts` | n/a | Fan-out point for alarm notifications |
| Lambda | `its-firewall-monitor-notifier` | no VPC | Formats each alarm and emails it through SES |
| Lambda | `its-firewall-monitor-remediator` | no VPC | Stops and starts a hung firewall when the guards allow it, then emails the result |
| SSM parameter | `/arl-monitoring/firewall/auto-restart` | n/a | Mode switch for the remediator: `enabled`, `dry-run`, or `disabled` |

### Data flow

```
Detection
  EventBridge (1 min) -> collector -> probe (its-mgmt-vpc) -> TCP 443 to FW1 10.251.253.4 and FW2 10.251.253.5
                         collector -> CloudWatch metric ARL/FirewallMonitor ManagementReachable (Firewall=fw1|fw2)
  Security VPC mgmt subnet flow log -> CloudWatch Logs -> metric filters -> Fw1/Fw2PanoramaFlowRecords
  EC2 and Transit Gateway publish StatusCheckFailed_Instance and BytesIn on their own

Alerting
  CloudWatch alarms (7) -> SNS its-firewall-alerts -+-> notifier Lambda -> SES -> email (every alarm)
                                                    +-> remediator Lambda -> EC2 stop/start -> SES -> email
                                                    +-> optional backup email (raw alarm, no SES or Lambda)
```

### Diagram

```mermaid
flowchart LR
  subgraph MGMT["its-mgmt-vpc"]
    PROBE["Lambda: probe<br/>TCP 443"]
  end

  subgraph SEC["its-security-vpc"]
    FW1["FW1 mgmt 10.251.253.4"]
    FW2["FW2 mgmt 10.251.253.5"]
    FLOW["Subnet flow log"]
  end

  subgraph ACCT["arl-its account, us-gov-west-1 (no VPC)"]
    EB["EventBridge<br/>every 1 min"] --> COLL["Lambda: collector"]
    COLL -->|invoke| PROBE
    COLL -->|PutMetricData| CW[("CloudWatch<br/>ARL/FirewallMonitor")]
    LOGS[("CloudWatch Logs")] -->|metric filters| CW
    EC2M[("AWS/EC2<br/>StatusCheckFailed_Instance")] --> ALARMS
    TGWM[("AWS/TransitGateway<br/>BytesIn")] --> ALARMS
    CW --> ALARMS{{"7 CloudWatch alarms"}}
    ALARMS -->|ALARM and OK| SNS(["SNS: its-firewall-alerts"])
    SNS --> NOTIF["Lambda: notifier"]
    SNS --> REM["Lambda: remediator"]
    SSM[/"SSM: auto-restart<br/>enabled | dry-run | disabled"/] -.->|mode| REM
    NOTIF --> SES["SES"]
    REM -->|"stop, wait, start<br/>(enabled only)"| EC2API["EC2 API"]
    REM --> SES
  end

  PROBE -->|"via Transit Gateway"| FW1
  PROBE --> FW2
  FW1 --- FLOW
  FW2 --- FLOW
  FLOW --> LOGS
  EC2API -.->|restarts| FW1
  EC2API -.->|restarts| FW2
  SES --> MAIL["jbt8@arl.psu.edu<br/>jbt8@psu.edu"]
```

### Design decisions

- **Four independent signals.** No single signal is trusted. EC2 status checks only prove the VM answers on its primary ENI, so they missed a dead PAN-OS management plane. The probe covers that. Flow logs and TGW traffic cover loss of Panorama contact and a silent data plane.
- **The probe runs in the its-mgmt-vpc.** That VPC has a route to the firewall management subnet through the Transit Gateway. The path does not cross the firewall data plane, so the probe still works when a firewall is hung.
- **The probe returns results and does not publish them.** It has no route to AWS APIs. The collector, outside any VPC, does the publishing. This avoids NAT gateways and VPC endpoints for a once-a-minute check.
- **Missing data means failure.** Every alarm except the EC2 status check treats missing data as breaching. If the probe, collector, or flow log stops, the alarm fires instead of going quiet. The EC2 status alarm treats missing data as healthy because a stopped instance publishes nothing and that is expected.
- **The alert path avoids the firewall.** The notifier is outside any VPC and reaches SES over the AWS service network. An outage of the Security VPC cannot block the alert about it.
- **Notifier and remediator are separate functions.** The notifier can only send email. Only the remediator can stop and start instances, and only the two firewall instances. A bug or timeout in the restart logic (up to about 12 minutes) cannot block alerts. The notifier does not read the mode switch, so alarm emails continue when auto-restart is `disabled`.
- **Alarm text lives on the alarm.** Each alarm description carries "what it means and what to do". The notifier only formats it, so operators can read the same guidance in the CloudWatch console.
- **The remediator holds no state.** A stop and start resets the instance `LaunchTime`, which is the loop guard. No database is needed.
- **Logging.** All Lambdas write the standard ARL log format. Every stop and start is logged at INFO with the instance ID and state change. The probe and collector log groups keep 30 days. The notifier and remediator log groups keep 365 days (see Restart history). The management subnet flow log group is set to 365 days in the template.

### Security and access

- The notifier and remediator each have their own IAM role, named `ARL-SES-Sender-FirewallNotifier` and `ARL-SES-Sender-FirewallRemediator` so the SES SCP allows them to send. The probe and collector roles keep their `its-firewall-monitor-*-role` names. Deploying changes to the `ARL-*` roles needs a Kion GlobalAdmin STAK (see the SCP note under Known limits).
- Remediator permissions: `ec2:StopInstances` and `ec2:StartInstances` on the two firewall instance ARNs only, `ec2:DescribeInstances` (read-only, no resource-level scoping exists), `kms:DescribeKey` and `kms:CreateGrant` on the firewall EBS key only (needed so EC2 can attach the encrypted volumes on start; `CreateGrant` is limited to AWS services), `ssm:GetParameter` on the one mode parameter, and `ses:SendEmail` restricted to the sender address.
- Probe security group allows egress only to TCP 443 in the firewall management CIDR. There is no inbound rule.
- `cloudwatch:PutMetricData` for the collector is restricted to the `ARL/FirewallMonitor` namespace.
- No secrets are stored. Everything uses IAM roles.

### Failure modes

| Failure | Result |
| --- | --- |
| Probe, collector, or flow log stops | Management and Panorama alarms fire (missing data is breaching) |
| Firewall hangs | Instance status and management alarms fire. The remediator restarts it if enabled and guards pass |
| Both firewalls down | Remediator restarts neither if the peer is stopped or stopping. A person decides |
| Restart fails or times out | Failure email with the manual start command. Lambda retries are off |
| SES rejects the message (unverified recipient while in sandbox) | Notifier raises so SNS retries. Remediator logs the error. Use the optional backup email for a path independent of SES |
| Remediator misbehaves | Set the SSM parameter to `disabled`. No redeploy needed |

## Files

| Path | Purpose |
| --- | --- |
| `aws/govcloud/monitoring/firewall-monitoring.yaml` | CloudFormation stack |
| `aws/govcloud/monitoring/lambda/probe/handler.py` | TCP probe |
| `aws/govcloud/monitoring/lambda/collector/handler.py` | Scheduled collector and metric publisher |
| `aws/govcloud/monitoring/lambda/notifier/handler.py` | SNS to SES emailer |
| `aws/govcloud/monitoring/lambda/remediator/handler.py` | Auto stop/start of a hung firewall (mode set in SSM) |
| `aws/govcloud/monitoring/tests/` | Unit tests |

## Deploy

Run from the repo root in **Git Bash** or **PowerShell**. Sign in first:

```
aws sso login --profile arl-its-govcloud
```

Run the unit tests:

```
python -m unittest discover -s aws/govcloud/monitoring/tests
```

Package the Lambda code and upload it to S3. This writes `aws/govcloud/monitoring/packaged.yaml`, which is generated and should not be committed:

```
aws cloudformation package --profile arl-its-govcloud --region us-gov-west-1 --template-file aws/govcloud/monitoring/firewall-monitoring.yaml --s3-bucket arl-cf-templates --s3-prefix firewall-monitoring --output-template-file aws/govcloud/monitoring/packaged.yaml
```

Deploy. `CAPABILITY_NAMED_IAM` is needed because the stack creates named IAM roles. The stack has `ARL-*` roles, so use a Kion GlobalAdmin STAK saved as the profile `arl-its-ctglobaladmin` (see `protected-iam-roles-and-deploys.md`). Confirm the identity first. The ARN should show `CT-GlobalAdmin` and account 890884507059:

```
aws sts get-caller-identity --profile arl-its-ctglobaladmin
```

```
aws cloudformation deploy --profile arl-its-ctglobaladmin --region us-gov-west-1 --stack-name arl-monitoring-firewall --template-file aws/govcloud/monitoring/packaged.yaml --capabilities CAPABILITY_NAMED_IAM --parameter-overrides AlertFromAddress=alerts@aws.arl.psu.edu
```

To add a backup email that receives the raw alarm without SES or Lambda, add `--parameter-overrides BackupAlertEmail=<address>`. The recipient must confirm the SNS subscription email.

## Test after deploying

1. **Probe reaches both firewalls.** Look at the probe logs. Both lines should say `Reachable=True`:
   ```
   aws logs tail /aws/lambda/its-firewall-monitor-probe --profile arl-its-govcloud --region us-gov-west-1 --since 5m
   ```
2. **Metrics are populating** (wait about 5 minutes). `ManagementReachable` for fw1 and fw2 should be 1. The Panorama flow metrics fill in once the firewalls next contact Panorama (up to 15 minutes).
3. **Force an alarm and confirm the email arrives.** This is the real SES test:
   ```
   aws cloudwatch set-alarm-state --profile arl-its-govcloud --region us-gov-west-1 --alarm-name its-fw2-management-unreachable --state-value ALARM --state-reason "Manual test of firewall alerting"
   ```
   An email with subject `[ALARM] its-fw2-management-unreachable` should reach jbt8@arl.psu.edu. CloudWatch resets the alarm on its next evaluation, which sends an `[OK]` email.
4. **If no email arrives,** check the notifier log:
   ```
   aws logs tail /aws/lambda/its-firewall-monitor-notifier --profile arl-its-govcloud --region us-gov-west-1 --since 15m
   ```

## Changing log retention

The stack's log groups are set by the `LogRetentionDays` parameter (default 30). To change it for the whole stack, redeploy with the new value and pass the recipient list explicitly too (see Deploy):

```
aws cloudformation deploy --profile arl-its-govcloud --region us-gov-west-1 --stack-name arl-monitoring-firewall --template-file aws/govcloud/monitoring/packaged.yaml --capabilities CAPABILITY_NAMED_IAM --parameter-overrides AlertToAddresses=jbt8@arl.psu.edu,jbt8@psu.edu LogRetentionDays=60
```

To change one log group right now without a redeploy (the next redeploy will reset it to the stack value):

```
MSYS_NO_PATHCONV=1 aws logs put-retention-policy --profile arl-its-govcloud --region us-gov-west-1 --log-group-name /aws/lambda/its-firewall-monitor-remediator --retention-in-days 60
```

Check the current retention of all the stack's log groups:

```
MSYS_NO_PATHCONV=1 aws logs describe-log-groups --profile arl-its-govcloud --region us-gov-west-1 --log-group-name-prefix /aws/lambda/its-firewall-monitor --query "logGroups[].[logGroupName,retentionInDays]" --output text
```

```
MSYS_NO_PATHCONV=1 aws logs describe-log-groups --profile arl-its-govcloud --region us-gov-west-1 --log-group-name-prefix /its/firewall-monitoring --query "logGroups[].[logGroupName,retentionInDays]" --output text
```

In PowerShell, drop the `MSYS_NO_PATHCONV=1 ` prefix. CloudWatch accepts only fixed retention values (for example 1, 3, 5, 7, 14, 30, 60, 90, 180, 365).

## Known limits and caveats

- **SES sandbox.** arl-its is in the SES sandbox, so every recipient must be a verified identity. The sender uses the verified domain identity `aws.arl.psu.edu` (SPF, DKIM, and DMARC pass, per `aws/govcloud/ses/evidence/2026-11-29/`). Verified recipient identities are `jbt8@arl.psu.edu` and `jbt8@psu.edu`. See `aws/govcloud/docs/centralized-ses-email-sending.md`.
- **Adding a recipient.** Verify the address in SES first, or SES rejects the whole message and nobody gets the alert. Run `aws sesv2 create-email-identity --profile arl-its-govcloud --region us-gov-west-1 --email-identity <address>`, have the owner click the link in the verification email (it expires in 24 hours), then redeploy with the full list: `--parameter-overrides AlertToAddresses=jbt8@arl.psu.edu,jbt8@psu.edu,<address>`.
- **Redeploys keep old parameter values.** `aws cloudformation deploy` does not pick up changed template defaults for parameters already set on the stack. Pass `--parameter-overrides AlertToAddresses=...` explicitly whenever the recipient list changes.
- **Role names match the SES SCP.** The notifier and remediator roles are `ARL-SES-Sender-FirewallNotifier` and `ARL-SES-Sender-FirewallRemediator` (renamed 2026-12-08, from `its-firewall-monitor-notifier-role` and `its-firewall-monitor-remediator-role`), so the SES SCP (`ARL-Deny-SES-Send-Except-Approved`) will not block them if it goes to Root. The cost: `ProtectRoles` in `ARL-Guardrails-Global` blocks an SSO admin from creating or changing `ARL-*` roles, so **any deploy of this stack that changes those roles needs a Kion GlobalAdmin STAK** (`CT-GlobalAdmin`). Deploys that only change Lambda code or alarm text worked with the SSO profile before the rename, but that was not retested after it. Use the STAK to be safe. See `protected-iam-roles-and-deploys.md`.
- **Update the sender parameter on redeploy.** The stack stores `AlertFromAddress`. A template default change does nothing until you pass `--parameter-overrides AlertFromAddress=alerts@aws.arl.psu.edu`. The deployed value is now `alerts@aws.arl.psu.edu`.
- **Planned restarts trip the alarms.** Restarting a firewall will fire the management and Panorama alarms for that firewall, then send OK emails.
- **Idle overnight traffic.** If the Security VPC is truly idle, `its-security-tgw-traffic-dropped` can fire falsely. The healthy baseline observed was several GB per hour. Tune `MinimumTgwBytesIn` if needed.
- **Lambda runtime.** The template defaults to `python3.12`, which works in GovCloud Lambda. The account's older functions use 3.8 and 3.9.
- **Unit tests use mocks.** Tests do not touch AWS. Install boto3 locally to run them (`pip install boto3`).
- **Retention.** The probe and collector log groups keep 30 days (`LogRetentionDays`). The notifier and remediator log groups keep 365 days (`HistoryLogRetentionDays`), a deliberate choice recorded here per the monitoring standard. They are tiny (about 15 KB and 25 KB after weeks of use) and hold the restart history. The older `/aws/vpc/flowlogs-paloalto-troubleshooting` group is not managed here. It was set to 90 days on 2026-11-27.
