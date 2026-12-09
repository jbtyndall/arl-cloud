# Firewall Egress Monitoring

Last updated: 2026-12-08

Detects an active firewall that is up and passing internal traffic but no longer forwarding HTTPS to the internet. Deploys to the ARL-ITS account (890884507059, us-gov-west-1) as stack `arl-monitoring-firewall-egress`. It sends email only, through the existing `its-firewall-alerts` topic. It never restarts or fails over anything.

**Status:** Deployed and verified 2026-12-07 in stack `arl-monitoring-firewall-egress`. The canary reaches both targets from the its-mgmt-vpc, both metrics populate, both alarms are OK, and the forced-alarm emails arrived. **No real failure has exercised either alarm, and the missing-data case was not tested.**

**Tested 2026-12-07:**

- 36 unit tests and template validation passed.
- The canary logged `Result=connected` for both targets and `AnyReachable=True` within 2 minutes of deploy, so the its-mgmt-vpc is allowed out through the firewall.
- `EgressReachable` and `UntrustHttpsPackets` both populated (the flow log metric at hundreds of thousands of packets per 5 minutes). Both alarms were OK about 7 minutes after deploy.
- `set-alarm-state` on `its-fw-internet-egress-failed` produced `[ALARM]` and `[OK]` emails to both recipients.

**Not tested:**

- Missing data (a stopped canary or flow log should alarm). The stack was not altered to simulate it.
- A real egress failure. Neither alarm has seen one, so the 5 minute and 15 minute timings are from design, not observation.
- The `its-fw-untrust-https-egress-stopped` email. Only the canary alarm was forced. Both alarms use the same topic and notifier.

**Startup noise:** both alarms went to ALARM for a minute or two right after deploy, because missing data counts as breaching and the metrics had no data yet. Expect `[ALARM]` then `[OK]` emails from each alarm on any deploy that recreates them.

Diagram: see the Diagram section below.

## Why this exists

On 2026-12-07, FW1 stopped forwarding internet-bound HTTPS from about 12:10 to 13:50 ET. Kion could not assume roles into AWS accounts because every outbound call to AWS APIs timed out. Nothing alerted. FW1 passed EC2 status checks, answered on its management port, kept talking to Panorama, and kept moving internal traffic through the Transit Gateway, so none of the four signals in `firewall-monitoring.md` noticed. Failing over to FW2 fixed it. The cause inside PAN-OS is still unknown. See `aws/govcloud/docs/networking/troubleshooting-palo-alto-vm-series-ha.md`.

## What it checks

| Alarm | Signal | Fires when |
| --- | --- | --- |
| `its-fw-internet-egress-failed` | A canary Lambda in the its-mgmt-vpc opens TCP 443 to each target every minute and logs one summary line | No target answered, or no result was logged, for 5 consecutive minutes |
| `its-fw-untrust-https-egress-stopped` | Packets leaving the firewall's public interface (10.251.253.71) to port 443, counted from the Security VPC flow log | Fewer than 10,000 packets per 5 minutes for 15 minutes |

Canary targets are `sts.us-gov-west-1.amazonaws.com` and `login.microsoftonline.us`. The alarm fires only when both fail, so one target having its own outage does not page anyone.

Missing data counts as a failure for both alarms. A dead canary or a stopped flow log alarms instead of staying silent.

Alarms send on ALARM and OK. The remediator ignores both, because it acts only on alarm names in its own rules table.

### Why two signals

- The canary reacts within about 5 minutes and tests the real path (Transit Gateway, active firewall, NAT, Internet Gateway). It does not depend on anyone using the network at the time.
- The flow log signal depends on real traffic, and flow logs arrive a few minutes late, so it is slower (about 15 to 20 minutes). It is independent of the canary, so a broken canary does not hide a real outage. It follows the untrust IP, which moves to the other firewall on failover, so it needs no change after a switch.

On 2026-12-07 the flow log signal alone would have alarmed around 12:30 ET. That is an estimate from the 5-minute data and has not been replayed through CloudWatch.

### Threshold basis

A 7-day query of the flow log (2026-11-30 to 2026-12-07) found the lowest normal 5-minute value at about 45,000 packets, the median at about 97,000, and one outlier at 6,900 on 11-30 around 14:10 ET. The only gap longer than 10 minutes was the incident. A threshold of 10,000 for 3 consecutive periods would have produced no false alarms that week. The outlier is a single bin, so 3 consecutive periods absorbs it. Tune `MinimumHttpsPacketsPer5Minutes` if overnight or holiday traffic turns out lower. The week sampled had no weekend or holiday low-traffic period beyond one weekend.

## What it does not do

- It does not fail over, restart, or change anything. A person decides.
- It does not find the cause. Only PAN-OS (session table, NAT, dataplane, system log) can say why the firewall stopped forwarding. Ask the network team before anyone reboots the firewall that failed, because a reboot clears that evidence.
- It does not see a rule that blocks only some sources. The canary tests the its-mgmt-vpc path. A policy that breaks only Kion's traffic leaves it green.
- It tests two destinations. A block on a different destination is not detected.

## What to do when an alarm fires

1. Check whether both alarms fired. Both together mean the internet path is down. The canary alone can mean a canary fault, so look at its log (below).
2. Check the other firewall alarms in `firewall-monitoring.md`. If those are quiet, the firewall is up but not forwarding.
3. Ask the network team to fail over to the standby firewall. Ask them to look at the failed unit's session table, NAT, and system log before it is restarted.
4. After failover, the canary alarm should clear in about 5 minutes. The flow log alarm clears in about 15 to 20.

Read the canary results for the last 15 minutes (PowerShell, or Git Bash with `MSYS_NO_PATHCONV=1` in front):

```
aws logs tail /aws/lambda/its-firewall-egress-canary --profile arl-its-govcloud --region us-gov-west-1 --since 15m
```

Each run logs one `Probed an internet target` line per target with the result and error, and one `Egress canary finished` line with `AnyReachable`. The error text tells you whether the connection timed out (traffic dropped) or the name did not resolve (DNS).

Alarm state changes for the last two weeks:

```
aws cloudwatch describe-alarm-history --profile arl-its-govcloud --region us-gov-west-1 --history-item-type StateUpdate --max-records 50 --alarm-name its-fw-internet-egress-failed --query "AlarmHistoryItems[].[Timestamp,HistorySummary]" --output text
```

## Components

| Component | Name | Purpose |
| --- | --- | --- |
| EventBridge rule | `its-firewall-egress-canary-schedule` | Runs the canary every minute |
| Lambda (its-mgmt-vpc) | `its-firewall-egress-canary` | Opens TCP 443 to each target and logs the result |
| Security group | `its-firewall-egress-canary-sg` | Allows outbound TCP 443 only. No inbound rule |
| Log group | `/aws/lambda/its-firewall-egress-canary` | Canary output. Retention 30 days (`LogRetentionDays`) |
| Metric filter | `ARL/FirewallEgress` `EgressReachable` | Counts runs where at least one target answered |
| Metric filter | `ARL/FirewallEgress` `UntrustHttpsPackets` | Sums packets from the untrust IP to port 443 in the existing flow log |
| Alarms | `its-fw-internet-egress-failed`, `its-fw-untrust-https-egress-stopped` | Send to `its-firewall-alerts` |
| IAM role | `its-firewall-egress-canary-role` | VPC and logging permissions only. No AWS API access, no secrets. The name avoids the `ARL-` prefix for the same SCP reason as the firewall stack |

The stack does not create the SNS topic, the notifier, or the flow log. It takes the topic ARN as a parameter (`AlertTopicArn`) and reads the existing log group `/aws/vpc/flowlogs-paloalto-troubleshooting`. Either stack can be deleted without touching the other.

## Data flow

```
Canary   EventBridge (1 min) -> canary Lambda (its-mgmt-vpc) -> TCP 443 via TGW, active firewall, NAT, IGW
         canary Lambda -> CloudWatch Logs -> metric filter EgressReachable -> alarm
Flow log Security VPC flow log (existing) -> metric filter UntrustHttpsPackets -> alarm
Alerting both alarms -> SNS its-firewall-alerts -> notifier Lambda -> SES -> email
```

Logging does not use the VPC network path, so the canary's result is recorded even when the firewall is dropping all internet traffic. The alert path does not depend on the firewall either.

## Diagram

![Firewall egress monitoring architecture](firewall-egress-monitoring-architecture.png)

The PNG is exported from `firewall-egress-monitoring-architecture.drawio` with the source embedded. Edit the `.drawio` and re-export. The Mermaid version below shows the same flow plus the two canary targets and the email recipients.

```mermaid
flowchart LR
  subgraph MGMT["its-mgmt-vpc"]
    CANARY["Lambda: egress canary<br/>TCP 443"]
  end

  subgraph SEC["its-security-vpc"]
    FW["Active firewall (FW1 or FW2)<br/>untrust 10.251.253.71"]
    IGW["Internet Gateway"]
    FLOW["Flow log<br/>flowlogs-paloalto-troubleshooting"]
  end

  subgraph ACCT["arl-its account, us-gov-west-1 (no VPC)"]
    EB["EventBridge<br/>every 1 min"] --> CANARY
    CLOG[("Canary log group")] -->|metric filter| M1[("EgressReachable")]
    FLOW -->|metric filter| M2[("UntrustHttpsPackets")]
    M1 --> A1{{"Alarm: its-fw-internet-egress-failed"}}
    M2 --> A2{{"Alarm: its-fw-untrust-https-egress-stopped"}}
    A1 -->|ALARM and OK| SNS(["SNS: its-firewall-alerts"])
    A2 -->|ALARM and OK| SNS
    SNS --> NOTIF["Lambda: notifier"]
    NOTIF --> SES["SES"]
  end

  CANARY -->|"via Transit Gateway"| FW
  FW -->|NAT| IGW
  IGW --> NET["Internet<br/>sts.us-gov-west-1.amazonaws.com<br/>login.microsoftonline.us"]
  CANARY -.->|result logged| CLOG
  FW --- FLOW
  SES --> MAIL["jbt8@arl.psu.edu<br/>jbt8@psu.edu"]
```


## Design decisions

- **A separate stack.** The remediator can stop and start firewalls. Detection code that sits beside that permission is a risk, and these alarms must never act. The remediator skips any alarm name that is not in its rules table, so new alarms on the shared topic cannot trigger it.
- **One Lambda, no collector.** The firewall stack needs a separate collector because its probe has no route to AWS APIs. Here the canary only logs, and a metric filter makes the metric, so no second function is needed.
- **Alarm only when every target fails.** One target alone failing is more likely that target's problem. The Microsoft target adds a non-AWS destination so an AWS outage does not look like a firewall failure.
- **Reads the existing flow log.** The log was created by hand during the 2026-11 troubleshooting. If someone deletes it, the flow log alarm fires on missing data. That is noisy, not silent. A stack-owned flow log would add about 17 GB per 90 days of storage.

## Deploy

Run from the repo root in **Git Bash** or **PowerShell**. Sign in first:

```
aws sso login --profile arl-its-govcloud
```

Run the unit tests:

```
python -m unittest discover -s aws/govcloud/monitoring/tests
```

Package the Lambda code and upload it to S3. This writes `aws/govcloud/monitoring/packaged-egress.yaml`, which is generated and should not be committed:

```
aws cloudformation package --profile arl-its-govcloud --region us-gov-west-1 --template-file aws/govcloud/monitoring/firewall-egress-monitoring.yaml --s3-bucket arl-cf-templates --s3-prefix firewall-egress-monitoring --output-template-file aws/govcloud/monitoring/packaged-egress.yaml
```

Deploy. `CAPABILITY_NAMED_IAM` is needed because the stack creates a named IAM role:

```
aws cloudformation deploy --profile arl-its-govcloud --region us-gov-west-1 --stack-name arl-monitoring-firewall-egress --template-file aws/govcloud/monitoring/packaged-egress.yaml --capabilities CAPABILITY_NAMED_IAM
```

## Test after deploying

1. **The canary reaches the internet.** Wait two minutes, then read the canary log. At least one target should say `Result=connected`, and the last line should say `AnyReachable=True`:
   ```
   aws logs tail /aws/lambda/its-firewall-egress-canary --profile arl-its-govcloud --region us-gov-west-1 --since 5m
   ```
   If both targets fail on the first runs, the its-mgmt-vpc may not be allowed out through the firewall. Do not treat that as a firewall outage. Ask the network team whether that VPC's traffic is permitted, or change the canary to run from a different VPC.
2. **The metrics populate.** After about 5 minutes, `EgressReachable` should be about 1 per minute and `UntrustHttpsPackets` should be tens of thousands per 5 minutes. Both alarms should be OK:
   ```
   aws cloudwatch describe-alarms --profile arl-its-govcloud --region us-gov-west-1 --alarm-names its-fw-internet-egress-failed its-fw-untrust-https-egress-stopped --query "MetricAlarms[].[AlarmName,StateValue]" --output text
   ```
3. **Force an alarm and confirm the email arrives.** This tests the alert path:
   ```
   aws cloudwatch set-alarm-state --profile arl-its-govcloud --region us-gov-west-1 --alarm-name its-fw-internet-egress-failed --state-value ALARM --state-reason "Manual test of egress alerting"
   ```
   An email with subject `[ALARM] its-fw-internet-egress-failed` should reach the recipients. CloudWatch resets the alarm on its next evaluation and sends an `[OK]` email.

Not tested: the missing-data case (stop the schedule on purpose and confirm the alarm fires), and a real egress failure. Step 1 passed on the first deploy.

## Known limits

- **One VPC path.** The canary shows that the its-mgmt-vpc can reach the internet through the firewall. It proved this on 2026-12-07 when both targets connected.
- **Flow log lag.** Flow logs arrive a few minutes after the traffic. The flow log alarm is the slow signal.
- **Quiet periods.** If real HTTPS traffic falls below 10,000 packets per 5 minutes for 15 minutes (a holiday, for example), the flow log alarm fires falsely. The canary is the check to trust in that case.
- **Email format.** The notifier used to append repo runbook paths to every alarm email. Recipients cannot see the repo, and for these alarms the path pointed at the restart procedure. Removed 2026-12-08 and verified on a forced alarm. Emails are now HTML (plain-text fallback) from `alerts@aws.arl.psu.edu`, with one SUMMARY section taken from the alarm description. Text between `**double asterisks**` shows in bold in the email, and the CloudWatch console shows the asterisks literally. The alarm descriptions say "ask NETM" for the network team. See `firewall-monitoring.md`.
- **Recipients.** Same two addresses as the firewall stack, so nobody else is told. See Open decisions in `docs/monitoring-standards.md`.
- **No severity levels,** as in the firewall stack.

## Files

| Path | Purpose |
| --- | --- |
| `aws/govcloud/monitoring/firewall-egress-monitoring.yaml` | CloudFormation stack |
| `aws/govcloud/monitoring/lambda/egress_canary/handler.py` | Canary function |
| `aws/govcloud/monitoring/tests/test_egress_canary.py` | Unit tests |
| `aws/govcloud/docs/firewall-egress-monitoring-architecture.drawio` | Architecture diagram |
