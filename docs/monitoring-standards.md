# Monitoring Standards

Last updated: 2026-12-02

Rules for any monitoring built for ARL's cloud environments, on any platform. The AWS firewall monitoring stack (`aws/govcloud/docs/firewall-monitoring.md`) is the reference implementation. Rules marked **Proposed** are not implemented there yet and need a decision (see Open decisions).

Operators of these systems are sysadmins, not developers. Every rule below exists so a sysadmin can understand an alert, act on it, and trust it.

## 1. Detection

1. **Use independent signals.** Never trust one platform health check. EC2 status checks reported a firewall as "ok" while its management plane was dead. Combine the platform's check with an active probe and a traffic or log-based signal.
2. **Missing data is a failure.** If the probe, collector, or log source stops, the alarm must fire. A dead monitor must not look like a healthy system. The one exception is a signal that is expected to disappear during normal operations (for example, a stopped instance publishes no status checks). Document the exception where it is set.
3. **Probe from the right place.** Run active checks from a location whose network path does not depend on the thing being monitored.
4. **Require sustained failure.** Alarm on several consecutive failed minutes, not a single blip. State the window in the alarm description.

## 2. Alerting

1. **The alert path must not depend on what it monitors.** Notification code runs outside the monitored network and reaches the notification service over the cloud provider's own service network.
2. **Alert on state changes, in both directions.** Send when a problem starts and when it clears. Do not repeat while the problem continues.
3. **Every alert says what it means and what to do.** Put that text on the alarm itself, so operators see the same guidance in the cloud console and in the email. The alert also names the runbook (doc path) for the full procedure.
4. **Email format.** Subject is `[STATE] alarm-name`, where STATE is `ALARM`, `OK`, or `NO DATA`. Sender is `aws@arl.psu.edu` for AWS. Body contains the description, current reason, time, and runbook.
5. **Use a backup path.** Keep an option for a raw alert that does not depend on the primary notifier (for example, a direct subscription on the topic).
6. **Proposed: severity levels.** See Open decisions.
7. **Proposed: send to a team address, not a person.** See Open decisions.

## 3. Automated remediation

Automatic fixes are allowed only when the cause is well understood and the fix is safe to repeat. All of these apply:

1. **Start in dry-run.** The new automation emails what it would have done and changes nothing. Review the dry-run results before enabling.
2. **One mode switch, outside the deployment.** Three modes: `enabled`, `dry-run`, `disabled`. Any other value means `disabled`. Operators change the mode with one command and no redeploy. A normal redeploy must not reset a mode set by hand.
3. **Alerts never depend on the mode.** Turning remediation off must not turn off the notification.
4. **Scope it tightly.** Permissions allow only the specific resources and actions the automation needs.
5. **Protect the primary.** If the failing resource is carrying traffic or work that has no live peer, alert and let a person decide.
6. **One at a time.** Skip if the peer is already being changed or is down.
7. **Loop protection without a database.** Use a property that resets when the fix runs (such as launch time) to refuse a second fix within a set period. The firewall stack uses 60 minutes.
8. **No automatic retries.** A failed fix must not trigger a second attempt on its own.
9. **Every action is visible.** Each action, dry run, skip, and failure is logged and emailed. A failure email includes the exact command to finish the job by hand.
10. **Say what it does not fix.** The doc lists the limits, including that the cause still needs investigating.

## 4. Logging

1. **Standard line format.** `[YYYY-MM-DD HH:MM:SS] [LEVEL] [run-id] message`, UTC. The run ID is a short value that ties together all lines from one invocation.
2. **Log every write at INFO** with what changed, old -> new. A stop or start logs the instance ID and state change.
3. **Log each decision.** Automation logs one line per alarm it evaluates, with the inputs, the action it chose, and the reason. A quiet log must mean nothing happened, not that logging is broken.
4. **Retention.** 30 days by default, set as a stack parameter. Longer retention is a deliberate choice recorded in the doc.

## 5. Naming and deployment

| Item | Convention |
|---|---|
| Stack or deployment | `arl-monitoring-<topic>`, for example `arl-monitoring-firewall` |
| Custom metric namespace | `ARL/<Topic>`, for example `ARL/FirewallMonitor` |
| Mode switch parameter | `/arl-monitoring/<topic>/auto-restart` (or the matching action name) |
| Alarm names | Start with the system area (for example `its-fw1-...`) so alarms sort and filter together |
| Infrastructure | Defined as code in the repo, deployed with one documented command. No console-only monitoring |

AWS-specific note: IAM role names for monitoring functions avoid the `ARL-` prefix because the `ARL-Guardrails-Global` SCP stops SSO admins from managing `ARL-*` roles. See `aws/govcloud/docs/firewall-monitoring.md`.

## 6. Testing

1. **Unit tests** cover the decision logic with no cloud calls. Keep decision code separate from the code that calls the cloud so it can be tested directly.
2. **Force an alarm after every deploy** and confirm the email arrives. This tests the whole alert path.
3. **Test the missing-data case** at least once by stopping a signal on purpose in a non-production setting, if one is available.
4. **State what has not been tested.** The doc says plainly which parts have not yet met a real failure.

## 7. Documentation

Every monitoring system has one doc in its platform folder with these sections: what it checks and when each alarm fires, what automation does and its limits, how to change the mode, how to review what automation did (with copy-paste commands), components and data flow, deploy steps, how to test after deploying, and known limits. Update "Last updated" when the system changes.

## 8. Mapping to other platforms

When Azure monitoring starts, follow the same rules. These are the expected equivalents. They have not been verified or tested.

| Concept | AWS (reference) | Azure (expected) |
|---|---|---|
| Alarm | CloudWatch alarm | Azure Monitor alert rule |
| Fan-out | SNS topic | Action group |
| Notifier and remediator code | Lambda (Python) | Azure Functions or Logic Apps |
| Mode switch | SSM Parameter Store | To be decided (App Configuration, Key Vault, or a Function app setting) |
| Infrastructure as code | CloudFormation | Terraform (`azure/terraform/`). Chosen 2026-12-02 because one tool covers Entra, billing, and Azure Resource Manager |
| Email | SES | To be decided |

## Open decisions

| # | Decision | Why it matters |
|---|---|---|
| 1 | **Severity levels.** The firewall stack has none. Everything is ALARM or OK. Suggest three: **Critical** (service down or at risk, act now), **Warning** (degraded or likely to fail, act today), **Info** (automation acted, no action needed). Each alarm gets one, shown in the subject, for example `[ALARM][Critical] ...` | Without it, a remediator "would-restart" email and a dead firewall look the same in an inbox |
| 2 | **Recipients.** The firewall alerts go only to `jbt8@arl.psu.edu` and `jbt8@psu.edu`. Suggest a shared team address or distribution list that includes the SysAdmin team, with the SES identity verified first | The sysadmins operate this system. If you are out, nobody is told |
| 3 | **After-hours path.** Email alone does not wake anyone. Decide whether Critical alerts need a second channel (text, Teams, or a paging tool) | A hung firewall went 28 hours unnoticed once. Email in an unwatched inbox repeats that |
| 4 | **Where Kion fits.** Decide whether Kion's own alerts or cloud rules replace or complement any of this | Avoids two systems alerting on the same thing |
