# IT-218700: MS Office (Office 365 apps approval)

Last updated: 2026-12-16

| Field | Value |
|---|---|
| Ticket | [IT-218700](https://help.arl.psu.edu/browse/IT-218700) |
| Requester | Bradley A. Winters (baw128) |
| Opened | Not given |
| Platform | Other (Entra ID and Microsoft 365 in Azure Government, tenant `arlpsu.onmicrosoft.us`) |
| Status | Reply sent 2026-12-16 with the checklist and evidence for John's items (Entra ID, M365, AD). Other owners' items still open |

## Request

> Office 365 apps approval

The ticket attaches `M365 Office Apps GCC High - Deployment Readiness Checklist.docx` (this folder). It has seven sections: Identity & Access Management, Endpoint Security, Data Protection, Compliance & Governance, Monitoring & Detection, Collaboration Controls, and Office-Specific Hardening. John's task: show evidence for Identity & Access Management and say what else he can provide as Global Administrator.

The Word lock file `~$65 Office Apps GCC High - Deployment Readiness Checklist.docx` in this folder is a temporary file. Do not commit it.

## Reply sent (2026-12-16)

Posted on the ticket, which has several participants. It answers the security reviewer's note that deployment should not proceed until the controls are configured, documented, and approved. John's final text:

> I added ...Checklist-jbt8Edit.docx with screenshots showing what comes from Entra ID, M365, and Active Directory:
>
> Identity and access; MFA, legacy auth, conditional access, privileged accounts, break-glass account, password policy, and PIV/CAC
>
> Audit logging and alerting
>
> External sharing, anonymous links, and guest access
>
> OneDrive controls

Attached: `M365 Office Apps GCC High - Deployment Readiness Checklist-jbt8Edit.docx` (John renamed the working copy). The reply does not list the items still owned by others or say the screenshots show configuration only, not approval. John's choice: the readers can see what is left on the checklist.

## What the reply is based on

Read-only calls against the live tenant on 2026-12-14 as `ss.jbt8` (Microsoft Graph, `graph.microsoft.us`), plus repo docs: `azure/docs/tenant-and-subscriptions.md` (Admin access, Conditional Access), `azure/docs/rbac-and-access.md`, `azure/docs/logging-design.md`, `azure/docs/build-checklist.md` (IAM10, IAM11, IAM11b, LOG04, LOG06), and `azure/terraform/logging/breakglass-alert.tf`.

### Identity & Access Management: what the tenant shows

| Checklist item | Evidence | Gaps to know before claiming "met" |
|---|---|---|
| MFA enforced for all users | `ARLPSU-Internal-Enforce MFA`: enabled, all users, all apps, browser and desktop/mobile clients, grant control MFA | Excludes break-glass, one user (`eeced0a3-55aa-4a07-a95e-8a2f3ad8e29f`, not identified), and three groups: `EID-M365-CBA-Bypass`, `Everyone-Guests-Only`, `EID-ServiceAccounts`. Guests have their own policy (`ARLPSU-Guests-AllResources-Allow-RequireMFA`, enabled). `ARLPSU-ServiceAccounts-Enforce MFA` is report-only, so service accounts are not forced to MFA. `Microsoft-managed: Multifactor authentication for users accessing all resources` is report-only. The CBA bypass group is probably certificate sign-in, which counts as MFA, but I did not verify that |
| Admin MFA | `ARLPSU-Admins-Enforce MFA`: enabled, targets 18 directory roles (includes Global Administrator `62e90394-...`), grant control MFA, break-glass excluded | None found beyond the break-glass exclusion |
| Legacy authentication disabled | `ARLPSU-All-Block Legacy Auth`: enabled, all users, all apps, client types Exchange ActiveSync and "other", block, no user exclusions. `Microsoft-managed: Block device code flow` is also enabled | One network is excluded (`CallTower IPs`, found 2026-12-16), so legacy auth is not blocked from those addresses. Probably for Teams dial-in, reason not confirmed. Document it |
| Conditional Access implemented | 17 policies. Enabled and blocking: legacy auth, risky sign-in controls, high-risk users, device code flow, non-US geography (`ARLPSU-All-Block-Geo-Non-US`), external access (`ARLPSU-Internal-Block External Access`), SIL limited to Chat. `ARLPSU-Internal-Block Online Apps` is disabled. `ARLPSU-All-Block-Offfice-365-Exchange-Online` is report-only | Conditional Access is managed in the portal, not Terraform, so there is no code record of it. Three policies are report-only. `TEST-Allow CBA or Authenticator` is enabled and its name says test |
| Privileged admin accounts separated | Day-to-day admins use separate `ss.<id>@arlpsu.onmicrosoft.us` accounts, eligible for Global Administrator through PIM (`tenant-and-subscriptions.md`) | The live read of Global Administrator members showed `admin@` (break-glass) and `ss.jbt8`. `ss.jbt8` showing as a member means the role was active at the time of the read, which fits a PIM activation, but I could not read the PIM eligibility schedule (Graph scope missing). The doc also says only 6 of 31 `ss.` accounts hold P2, an outside figure John has not verified (IAM05) |
| Emergency break-glass accounts established | `admin@arlpsu.onmicrosoft.us`: standing Global Administrator, YubiKey in the safe, excluded from the Conditional Access policies above. Sign-in alert `alert-logging-breakglass-signin` is built and verified (severity 0, every 5 minutes, emails `azure@`) | Only one account. Microsoft recommends two (IAM11b, waits on safe access). A real `admin@` sign-in has not been tested against the alert |
| Password policy documented | Not found in the repo | The domain read was cut off and was not conclusive. `arl.psu.edu` was not seen, and the Microsoft-owned `ctgov.services` domains showed "never expires". Cloud-side expiry does not matter for synced accounts anyway. Identity is synced from on-premises AD, so the password policy probably lives there. Not documented |
| PIV/CAC integration evaluated | Indirect only: the `EID-M365-CBA-Bypass` group and the `TEST-Allow CBA or Authenticator` policy suggest certificate-based authentication is in use or being tried | Not documented. I could not read the authentication methods policy (403, missing scope). Someone needs to say whether CBA is evaluated, piloted, or live |

### What I could not read

- Authentication methods policy (CBA, FIDO2, Authenticator settings): 403, the CLI token lacks the Graph scope.
- Security defaults state: same 403. It should be off if Conditional Access is in use, but I did not confirm it.
- PIM role assignment schedules: `PermissionScopeNotGranted`.
- Any Microsoft 365 admin center, Purview, Defender for Endpoint, or Intune setting. None of the other six checklist sections were checked.

### Extra evidence John can provide as Global Administrator

Identity section, from the portal because the CLI cannot read them:

1. Entra, Protection, Conditional Access, Policies: the full list view showing name and state, plus the detail page for `ARLPSU-Admins-Enforce MFA`, `ARLPSU-Internal-Enforce MFA`, and `ARLPSU-All-Block Legacy Auth`.
2. Entra, Roles and administrators, Global Administrator: assignments tab showing eligible, active, and expiring, to prove admins are not standing.
3. PIM settings for Global Administrator (activation maximum, MFA, justification). The Azure Owner settings are still unrecorded (IAM10), so do the same for Global Administrator.
4. Entra, Authentication methods, Policies: shows CBA, FIDO2, and Authenticator state. Answers the PIV/CAC line.
5. Entra, Properties, Manage security defaults: shows Disabled.
6. Entra, Authentication methods, Password protection, and the on-premises password policy if it lives in AD.
7. A sign-in log entry for a normal user showing Conditional Access "Success" and MFA satisfied.

Other sections where the repo already has evidence:

- Monitoring & Detection: Entra sign-in, audit, and risk logs flow to Log Analytics workspace `log-arlpsu` and to `starlpsulogarchive` (365-day version-level immutability, currently **unlocked**), with a silent-source alert and the break-glass alert (`logging-design.md`, LOG04, LOG07). Gaps: retention is 90 days interactive and the 365-day decision is not made (LOG06), and SIEM ingestion into Splunk or Cortex is not built (LOG03). The Entra logs are not the same as the Microsoft 365 Unified Audit Log in Purview. Whether that one is on and how long it is kept is unverified.
- Compliance & Governance: "Audit log retention configured" has the same LOG06 gap.
- Endpoint, Data Protection, Collaboration, and Office hardening: nothing in this repo. Those come from Intune, Defender, Purview, SharePoint, and Group Policy owners, not from the cloud platform.

## Update (2026-12-16)

John sent portal screenshots of the policy list and `ARLPSU-Internal-Enforce MFA` (Include and Exclude tabs). The list matches the live read: 17 policies, with Report-only on `ARLPSU-All-Block-Offfice-365-Exchange-Online`, `ARLPSU-Guests-SelectResources-Block`, `ARLPSU-ServiceAccounts-Enforce MFA`, and the Microsoft-managed MFA policy, and Off on `ARLPSU-Internal-Block Online Apps`. The Confluence page "Conditional Access Policies" (CloudEnablement, ID 251361559) is version 1 from Sept and Oct 2025 and is stale: old policy names, no Geo, Guest, COBO, SIL, or TEST policies, and it implies Online Apps is active. It is not John's page, so it was not changed.

Read-only follow-up on `ARLPSU-Internal-Enforce MFA`:

- Ten directory roles are excluded (names resolved by `directoryRoleTemplates` on 2026-12-16): Global Administrator, User Administrator, Helpdesk Administrator, Billing Administrator, Exchange Administrator, SharePoint Administrator, Security Administrator, Conditional Access Administrator, Password Administrator, and Directory Synchronization Accounts. Nine are in the 18 roles targeted by `ARLPSU-Admins-Enforce MFA`. **Directory Synchronization Accounts (`d29b2b05-8046-44ba-8758-1e26182fcf32`) is not.** The Confluence page ties it to a "Require MFA for Sync Account Outside ARL" policy that no longer exists. Until that is resolved, no MFA policy covers that role. The block on external access may still stop it from outside the allowed locations, which is unverified.
- Excluded resources, three apps resolved by service principal lookup: Microsoft Intune, Microsoft Intune Enrollment, and `[Storage Account] stfslogixabki.file.core.usgovcloudapi.net` (an Azure Files account, probably FSLogix, reason not confirmed).
- Excluded network: `CallTower IPs`. All six guest types are excluded and are covered by `ARLPSU-Guests-AllResources-Allow-RequireMFA`.
- User `eeced0a3-55aa-4a07-a95e-8a2f3ad8e29f` is Luis T. Serrano (Test 365), the cloud-only Exchange Hybrid test account. The 2026-12-14 read listed it as excluded from this policy. The 2026-12-16 read and the portal show only `admin@`, and the portal says the policy was last modified 2026-11-12. Cause not found.

### Evidence log

- Captured 2026-12-16 (13 screenshots): policy list, `ARLPSU-Internal-Enforce MFA` (Include, Exclude, Target resources both tabs, Network both tabs, Grant), `ARLPSU-Admins-Enforce MFA` (Include with "18 selected", Grant with MFA and ARLPSU-TOU), and `ARLPSU-All-Block Legacy Auth` (overview, Client apps, Grant). Legacy auth also excludes the `CallTower IPs` network, and so does `ARLPSU-Admins-Enforce MFA` along with the FSLogix storage account resource.
- `ARLPSU-Internal-Block External Access` has no role exclusions, so the Directory Synchronization Accounts role is blocked there unless the sign-in comes from an excluded network (AWS GovCloud, CallTower IPs, DC NAT, Host NAT, NetSkope, SIL REN NAT, VPN NAT) or a device matching the filter (ServerAD-joined or company-owned). Read from policy config, not tested with a sync sign-in.
- 2026-12-16: John also captured the sign-in log entry (Conditional Access and Authentication details tabs), PIM Global Administrator Eligible and Active tabs, the `admin@` user page, the break-glass alert rule, the authentication methods list, and the PIM role settings. Rule from John: show an outside reviewer only what the checklist line asks for. The alert rule, PIM settings, and full authentication methods list are held back.
- 2026-12-16: Evidence added to the Word checklist copy in John's Downloads (`... Checklist (2).docx`), directly under each checklist item it supports: 16 screenshots (sign-in shots cropped to the details pane) and two role tables. No new headings or captions. John rejected the first layout, which added headings and captions in a separate evidence block. Images are in `Downloads\it-218700-evidence\`, with a backup of the original copy. Not in the repo, because the screenshots show account names and IP addresses.
- 2026-12-16: PIV/CAC line answered with the Certificate-based authentication Enable and Target (Include) screenshot: enabled, targeting `EID-M365-CBA-Enabled` and `EID-Guests-CAC-Enabled`. The Exclude tab (`EID-M365-CBA-Bypass`) was left out on purpose. John decided to include no prose beyond captions.
- 2026-12-16: John asked about Monitoring & Detection and Collaboration Controls. Tenant-setting evidence is his (Purview audit page, sharing settings, guest settings). The "documented", "approved", and "defined" lines need documents from other owners. Confluence title search found no Teams or SharePoint governance or data ownership page, and nothing for tenant-wide sharing. Added the External collaboration settings screenshot under the Collaboration Controls list (guest access: most restrictive guest access, no one can invite, self-service sign-up off, invitations allowed to any domain). It shows the setting only, not an approval.
- 2026-12-16: Added the SharePoint admin center Sharing page screenshot under both "External sharing policy approved" and "Anonymous links evaluated and restricted". It shows SharePoint and OneDrive external sharing set to "Only people in your organization", default link type "Only people in your organization", and "Anyone with the link" greyed out. The "More external sharing settings" section was collapsed. It shows the setting only, not an approval.
- 2026-12-16: Added the Purview Audit Search page under "Unified Audit Logging enabled" (search form loads, no "start recording" banner, no searches run) and the Defender Alert policy list under "Alerting configured" (49 policies, most enabled). The audit shot shows the absence of an off-banner. It does not show the `UnifiedAuditLogIngestionEnabled` value. The break-glass alert rule shot was not used.
- 2026-12-16: Reused the SharePoint Sharing shot under "External sharing reviewed and approved" (Data Protection). Added the Microsoft 365 admin center Integrated apps shot under "Office add-ins reviewed and approved": two admin-deployed items, both Fortra DCS One (Outlook, and Word/Excel/PowerPoint), status OK, last modified 2026-09-15. It shows what is deployed, not who reviewed or approved it. Not shown: whether users can install their own add-ins. Audit log retention is Cyber's, not John's. OneDrive controls shot is pending.
- 2026-12-16: John removed the Integrated apps shot from the doc ("Office add-ins reviewed and approved" has no evidence). The SharePoint admin center OneDrive Sync page shows all three options unchecked: sync button, "only on computers joined to specific domains", and block file types. Not used as evidence. OneDrive Retention reads 180 days and Storage limit 1024 GB on the Settings list. Open question: whether `ARLPSU-Internal-Block External Access` already limits OneDrive sync to managed devices (device filter mode not confirmed).
- 2026-12-16 (change made by John in the SharePoint admin center, Settings, OneDrive Sync): "Allow syncing only on computers joined to specific domains" changed from unchecked to checked, with one AD domain GUID listed (the arl.psu.edu domain, read with `Get-ADDomain`). "Show the Sync button" and "Block upload of specific file types" stay unchecked. Undo: untick the box and save. The panel shot is under "OneDrive controls established". Not yet verified: that a domain-joined PC still syncs and a non-domain PC is refused (can take up to 24 hours to propagate), that every ARL computer joins this one domain, and Mac behavior. Sysadmins to watch for sync tickets.
- 2026-12-16: John captured the password policy himself. Added the Group Policy Management shot (GPO "ARL Domain Policy", Account Policies/Password Policy, collected 2026-12-16 16:35) under "Password policy documented", cropped to the policy pane: history 24, max age 180 days, min age 1 day, min length 15, complexity enabled, reversible encryption disabled. Not confirmed: that this GPO is the effective domain policy (`Get-ADDefaultDomainPasswordPolicy`) and whether fine-grained policies override it for admins. The Entra Connect Sync page (Password Hash Sync Disabled, Pass-through authentication Enabled with 3 agents, Seamless SSO and federation Disabled) was not used. With pass-through authentication, passwords are checked against on-premises AD at sign-in, so the AD policy is the one that applies to synced users.
## Open items

- Checklist items owned by others, with no evidence yet: endpoint security, data protection (labels, DLP), retention and eDiscovery, audit log retention (Cyber), SIEM integration and log ingestion, security monitoring procedures, Teams and SharePoint governance, data ownership, Office hardening, and "Office add-ins reviewed and approved". John is not collecting these.
- "Approved" lines (external sharing, guest access) have settings evidence but no approval document.
- Decide whether the Directory Synchronization Accounts role needs an MFA or location policy, and confirm why the FSLogix storage account is excluded.
- Decide what to do about the three report-only policies, the disabled `ARLPSU-Internal-Block Online Apps`, and `TEST-Allow CBA or Authenticator` if anyone asks.
- Find out why the test account's exclusion disappeared from `ARLPSU-Internal-Enforce MFA` (Entra audit log, if John did not remove it), and identify user `f30b9908-ce6c-4fc1-bb05-68fa50e97b92` excluded on the external access block.
- Verify the OneDrive sync restriction: a domain-joined PC still syncs, a non-domain PC is refused (up to 24 hours to propagate), every ARL computer joins this one domain, and Mac behavior.
- Confirm `Get-ADDefaultDomainPasswordPolicy` matches the GPO shot, and whether fine-grained policies override it for admins.
- One break-glass account until IAM11b is done. Do not say "accounts" (plural).
- Confirm Bradley's scope: the checklist says GCC High, and this tenant is Azure Government.
- Held back on purpose, available if asked: break-glass alert rule, PIM role settings, full authentication methods list, Entra Connect Sync page, Target resources and Network exclusion shots, Integrated apps.
