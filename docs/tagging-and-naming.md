# Tagging and Naming Standards

Last updated: 2026-12-03

Applies to AWS and Azure. Azure resource naming details are in `../azure/docs/naming-and-tagging.md`.

Status: STANDARD, new as of 2026-12-01. Existing AWS resources were not audited against it. Items marked **Verify** were not tested.

## Rules

1. Lowercase for cloud resources and subscriptions or accounts. Assignment group prefixes (`APP-`, `DEP-`, `AZ-`, `LIC-`) are always uppercase, and the rest of an assignment group name is Title Case. See [Assignment group names](#assignment-group-names).
2. Hyphens between words. No underscores, no spaces in names. Within an assignment group name, a hyphen separates segments, and a multi-word segment is written together (`OfficeAddin`).
3. Mirror AWS in Azure unless there is a reason not to. Record the reason.
4. The last segment of a group name says what the group grants, deploys, or assigns (a role, an access level, or what is deployed), so names can be split from the right.
5. Names stay short. Purpose and owner go in the description or a tag.

## Accounts and subscriptions

| Rule | Detail |
|---|---|
| Platform | `arlpsu-<function>`: `arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops` |
| ITS workloads | `arl-its-<team>`, created by Kion like any project. Today: `arl-its-infrastructure` (Infrastructure group: Rancher, Splunk, the Exchange witness). The hand-built `arl-its` is being retired. AWS `ARL-ITS` keeps its name |
| Projects | `arl-<project>`, created by Kion. Kion's naming template must match this before the first project goes through it |
| Test project | `arl-its-testproject`. A fake research project that tests the Kion workflow. It is not a sandbox |

`arlpsu-cloudops` holds the platform team's own operations: Terraform state, the Kion cost export, and later automation. It was named `arlpsu-shared` until 2026-12-03. Renamed because "shared" described who uses it, not what it is. Project workloads never go there.

## Assignment group names

These are Entra groups whose membership assigns something: a license, access to an app, a deployment, or an Azure role. Other Entra groups are not covered, including the existing `AWS-` groups, mail and distribution groups, and file share groups.

Hyphen-separated, with what the group grants, deploys, or assigns last. The prefix is always uppercase. Every segment after it is Title Case, with no separators inside a segment. A product name drops its spaces and keeps its capitals ("DCS One" becomes `DCSOne`), and the same token is used in `APP-`, `DEP-`, and `AZ-` so one search finds them all.

| Prefix | Purpose | Examples |
|---|---|---|
| `LIC-` | License assignment | `LIC-M365-E5` |
| `APP-` | Sign-in or role access to an Entra Enterprise App. See [`APP-` groups and AIM](#app--groups-and-aim) | `APP-DCSOne`, `APP-ARLEX-User` |
| `DEP-` | Deployment targeting: who gets software or an add-in pushed to them. Not access to an Enterprise App | `DEP-DCSOne-OfficeAddin`, `DEP-DCSOne-OutlookAddin` |
| `AZ-` | Azure RBAC at a scope. See [`AZ-` groups](#az--groups) | `AZ-ARLPSU-Owner`, `AZ-ARLPSUNetwork-NetworkContributor` |

- `APP-` and `DEP-` stay separate. The DCS One Enterprise App is the link between DCS One and Entra, and its access groups are `APP-`. The DCS One Office and Outlook add-ins are not that Enterprise App. Their groups only decide who receives the add-in, so they are `DEP-`.
- Keep `DEP-` groups out of the `APP-` namespace. AIM creates, registers, and cleans up `APP-` groups. A reader who sees `APP-` expects an Enterprise App behind it.
- Give the Outlook add-in group the same shape as the Office one: `DEP-DCSOne-OutlookAddin`.
- `APP-ARLEX-Role-User` becomes `APP-ARLEX-User`. Names carry no `Role-` or `AppRole-` token. See the AIM note below before renaming any group AIM created.
- `LIC-` segments are product codes (`M365`, `E5`) and are written as the vendor writes them.
- The existing AWS groups (`AWS-Global-*`, `AWS-<Project>-Admins`, `APP-AWSCommercial-Role-<PermissionSetName>`) are not renamed in place. They are replaced by Entra-only Kion project groups. See [Kion project groups](#kion-project-groups). Until each replacement is working, leave the old group alone.
- Display names in Entra are not unique. Search for a name before creating a group.
- Renaming a group does not change its object ID, so assignments by ID keep working. Check for scripts or dynamic rules that reference the old name. **Verify** per group.

### Descriptions

Every group gets a description. It is one short sentence. Unlike the name, it writes the product as people read it ("DCS One", not `DCSOne`). `APP-` descriptions are what AIM writes, so use the same wording for groups made by hand.

| Group | Description pattern | Example group | Example description |
|---|---|---|---|
| `APP-<App>` | `Grants access to <App>` | `APP-DCSOne` | `Grants access to DCS One` |
| `APP-<App>-<Audience>` | `Grants access to <App> for <Internal or Partner> users` | `APP-ARLEX-Partner` | `Grants access to ARLEX for Partner users` |
| `APP-<App>-<Role>` | `Grants the <Role> role in <App>` | `APP-ARLIdentityManager-HelpDesk` | `Grants the Help Desk role in ARL Identity Manager` |
| `DEP-<Product>-<Thing>` | `Deploys the <Product> <thing>` | `DEP-DCSOne-OfficeAddin` | `Deploys the DCS One Office add-in` |
| `LIC-<Product>-<Edition>` | `Assigns the <Product name> <Edition> license` | `LIC-M365-E5` | `Assigns the Microsoft 365 E5 license` |

Spell out the product in the description even when the name uses a short code (`M365` becomes Microsoft 365). If a license group turns features off, say so in the same sentence (`Assigns the Microsoft 365 E5 license without Teams`) instead of adding a second pattern.

`AZ-` descriptions follow their own pattern. See [`AZ-` groups](#az--groups).

### `APP-` groups and AIM

ARL Identity Manager (AIM) creates and manages `APP-` groups. It is the only tool that should create them, so its behavior sets what is practical here.

- AIM builds the name from the App's name. It drops every character that is not a letter or a digit and keeps the capitals, so "Digital Thread" becomes `DigitalThread` and "DCS One" becomes `DCSOne`. It cannot produce a hyphenated app token such as `DCS-ONE`. That is why the standard writes product names this way everywhere.
- AIM has three kinds of `APP-` group:

| Kind | What it is | Name |
|---|---|---|
| Access Group | Gives access to the App | `APP-<App>` |
| Role Group | A group the app reads from the sign-in token | `APP-<App>-<Name>` |
| App Role Group | A group assigned to a real Entra app role | `APP-<App>-<Name>` |

- The name does not say which kind a group is. AIM knows the kind from its own database, and the description says what the group does. Decided 2026-12-01. AIM still creates `Role-` names until the change is built, and existing groups keep the names they have.
- A group limited to one audience gets `-Internal` or `-Partner` added to the end of its name.
- AIM creates the group, registers it with the App, and assigns it to the App's Enterprise App.
- AIM keeps the case of the App's name, so names come out as an uppercase prefix followed by Title Case (`APP-DigitalThread-Reviewer`). That matches the standard. Uppercasing everything after the prefix buys nothing, because Entra matches names without regard to case, and it hurts readability.
- Do not rename AIM-created groups by hand. Check that nothing matches on the old name first, for example an app that reads group names from the sign-in token. **Verify** per app.

### Kion project groups

A Kion project gets one Entra group per cloud access role, for example `ProjectAdmin`. The group is created in Entra, not AD. It is provisioned to Kion by SCIM, and Kion assigns it to the project. The group may also need to reach the AWS GovCloud and AWS Commercial Enterprise Apps, which provision it to IAM Identity Center.

Name: `APP-Kion-<Project>-<Role>`, for example `APP-Kion-ARLITS-ProjectAdmin`. Use Kion's role name for `<Role>`. The project token drops the hyphen (`arl-its` becomes `ARLITS`), like any other multi-word segment.

Description: `Grants the <Role> role in the <Project> Kion project`, for example `Grants the ProjectAdmin role in the ARL-ITS Kion project`.

- **Verify** whether the AWS Enterprise Apps need the group at all. If Kion manages the IAM Identity Center assignments itself, the group only needs to reach the Kion Enterprise App, and the name above is final.
- If the group does have to be assigned to the AWS Enterprise Apps too, those Apps and Kion form a peer set in AIM (see the AIM repo's `decisions/2026-12-01 Peer Apps share groups.md`). A peer set's name cannot match any App, so the groups become `APP-KionCloud-<Project>-<Role>`. Use `KionCloud` for the set.
- Azure RBAC for the same project is a different mechanism and stays `AZ-`. A project group does not replace it.
- AWS ARLPSU-LogArchive is Kion-managed (roles `cloudtamer-service-role` and `CT-*`, checked 2026-12-01). The Azure platform subscriptions (`arlpsu-logarchive`, `arlpsu-network`, `arlpsu-cloudops`) follow the same model: attached to the Kion project "ITS Organization Management" for spend reporting (KION-09, started 2026-12-03), with Kion holding Reader only at `mg-platform`. No Kion cloud access roles or cloud rules apply to them.

### `AZ-` groups

Format: `AZ-<Scope>-<Role>`. Decided 2026-12-01.

Examples: `AZ-ARLPSU-Owner`, `AZ-ARLPSU-Reader`, `AZ-ARLPSUNetwork-NetworkContributor`, `AZ-ARLPSULogArchive-StorageBlobDataReader`, `AZ-ARLPSULogArchive-LogAnalyticsReader`.

- The scope is the management group or subscription where the role is assigned. Drop `mg-`, remove the hyphens, and write acronyms in capitals (`mg-arlpsu` becomes `ARLPSU`, `arlpsu-network` becomes `ARLPSUNetwork`).
- The name does not say whether the scope is a management group or a subscription. A management group name must never match a subscription name. Subscriptions start with `arlpsu-` or `arl-`, and no subscription is named `arlpsu`, so there is no collision today.
- Name the scope where the role is assigned, not where a subscription currently sits. Subscriptions move between management groups.
- The role is the Azure built-in role name with the spaces removed. **Verify** the exact name with `az role definition list` before creating a group.
- Cloud-only groups. Do not sync them from on-premises AD.
- The description says where the role applies: `<Role> on <management group|subscription> <name>[ and every subscription below it].`
- No `AZ-` groups for Kion projects. Project access goes through Kion project groups. See [Kion project groups](#kion-project-groups).
- Splunk and Cortex are machine identities. They get direct role assignments, not groups.

## Tags

Same keys in AWS and Azure. Key names have spaces and capital letters exactly as shown, to match the existing AWS firewall tags and the arlex resource group.

| Key | Value | Required on |
|---|---|---|
| `Billing Code` | Penn State billing code, for example `01540.01` | Every resource group (Azure), every resource that costs money (AWS) |
| `Application` | What it is part of, for example `Firewall`, `arlex` | Same |
| `Environment` | `prod`, `test`, or `dev` | Same |
| `Owner` | A team name or group email, not a person | Subscriptions, accounts, and resource groups |
| `Name` | Short hostname or resource name | AWS resources that support it |

- Do not use tags to carry what the name already says. `Application` and `Environment` are the exceptions because Kion and cost reports filter on them.
- No tags that record who built it or with what (`CreatedBy`, `tf_module`). Planet's Terraform tags in `arl-hub-sub` are not carried forward.
- **Verify** what tags Kion applies to subscriptions and accounts it creates, and whether it enforces any. Reconcile with this table before the first Kion project.
- Azure tags do not inherit. A resource group tag is not on the resources inside it. Inheritance needs Azure Policy. See the Azure doc.
