# Azure Guardrails and Project Roles

Last updated: 2026-12-07

Status: DESIGN. Nothing is built. Kion behavior in Azure was tested 2026-12-06 (KION02). This replaces the "Candidate policies" list in `networking/azure-networking-design.md` Section 9. Items marked **Verify** have not been checked against Azure Government documentation or the live tenant. Tracked as POL and KION-07 in `build-checklist.md`.

## Why this comes before Kion creates projects

Kion holds Owner on `mg-projects`. Once KION-02 runs, Kion can create subscriptions there, and today nothing would constrain them: no Azure Policy, no Activity Log export, and no Defender. In AWS, the SCPs and the trail existed before the first project. Azure needs the same order. The policy baseline (POL-01 to POL-08), the Activity Log export (LOG-05), and Defender (DEF-01) come before KION-02.

## How AWS does it today

Checked 2026-12-02 in `gids-dcs` and `cino-de`, read-only.

| Layer | What it is | Effect |
|---|---|---|
| SCP `ARL-Guardrails-Global` (Root) | Protects logging, CloudWatch, `ARL-*` and `CT-*` roles, account settings, and RAM | Real deny for everyone except the exempt roles |
| SCP `ARL-Guardrails-DenyIGW` (Root) | Denies creating or attaching IGWs and EIGWs, and creating or accepting VPC peering | Real deny for everyone except `ARL-ITSCloudAdminRole`, `CT-GlobalAdmin`, and `cloudtamer-service-role` |
| Kion cloud access role `CT-ProjectAdmin` | IAM role with `AdministratorAccess`, `ARL-DenyVPCModifications`, and `ARL-RestrictServices` | What project admins get |
| `ARL-DenyVPCModifications` | Denies about 120 EC2 actions on VPCs, subnets, route tables, NACLs, TGW, VPN, peering, NAT, IGW, flow logs, and DHCP options, plus Route 53 Resolver writes | Project admins cannot change their network |
| `ARL-RestrictServices` | Denies IAM identity-provider and account settings changes, Cognito, Directory Service, Direct Connect, Outposts, RAM sharing, and unencrypted RDS and Aurora | Project admins cannot add their own identity source or share resources out |

**AWS gap found during this check.** The IAM Identity Center permission set `ProjectAdmin` (`ps-79073ca0fb86ada8`, created 2026-10-29) is bare `AdministratorAccess`, with no inline policy, no customer managed policy, and no permissions boundary. It is assigned to 14 project groups across 13 accounts, for example `AWS-CINO_DE-Admins` and `APP-AWS-GovCloud-CMS-J9-RAG-Admins`. Anyone signing in through the AWS access portal with that set does not get `ARL-DenyVPCModifications`. Only the SCPs apply, and they cover IGW and peering, not route tables, subnets, or TGW attachments. Tracked in `../../aws/README.md` Open work.

## How Azure differs

- **`NotActions` is not a deny.** A custom role with `NotActions` only subtracts from that role. If the same person gets the action from any other role, they have it. In AWS, an IAM deny wins over any allow. Azure has no general-purpose deny in RBAC.
- **Azure Policy is the real deny.** A `deny` effect blocks the request no matter who sends it, Owner included. A policy assigned at `mg-arlpsu` cannot be removed by anyone without rights at `mg-arlpsu`. Kion and project admins have none.
- **Policy cannot exempt a principal.** SCPs exempt roles by ARN. Azure Policy judges the resource, not the caller. So the policies describe the allowed state (for example "every subnet routes 0.0.0.0/0 to the firewall"), and the platform's own deployments meet that state. Anything that must break the rule gets a policy exemption at a named scope, which is logged.
- **Owner can grant roles.** The AWS equivalent of `AdministratorAccess` is Owner, because both include identity. In Azure, that means a project admin can give any role to anyone, guests included, which would get around `NotActions`. The project role constrains role assignment with a condition.

## Policy baseline

Assigned at `mg-arlpsu`. `mg-platform` is excluded with `notScopes` where a policy would block the platform's own work (marked below). Start new deny policies in `audit` for a week where existing resources might fail them, then switch to `deny`.

| ID | Policy | Effect | Scope | Mirrors |
|---|---|---|---|---|
| POL-01 | Allowed locations: `usgovvirginia` only (NET-01). Uses the built-in policies for resources and for resource groups | Deny | `mg-arlpsu` | None in AWS (GovCloud is one partition) |
| POL-02 | NIST SP 800-171 Rev. 2 built-in initiative | Audit | `mg-arlpsu` | Security Hub standards. Replaces the subscription-level assignment in `arl-hub-sub` |
| POL-03 | Deny public IP addresses | Deny | `mg-arlpsu`, `notScopes` `mg-platform` | `ARL-Guardrails-DenyIGW` |
| POL-04 | Deny VNet peering unless the remote VNet is the hub | Deny | `mg-arlpsu`, `notScopes` `mg-platform` | `ARL-Guardrails-DenyIGW` (peering) |
| POL-05 | Deny VPN gateways, ExpressRoute gateways and circuits, Virtual WAN, NAT gateways, Azure Firewall, and Bastion | Deny | `mg-arlpsu`, `notScopes` `mg-platform` | `ARL-DenyVPCModifications` (VPN, NAT, IGW) |
| POL-06 | Every subnet must have a route table, and that route table must send `0.0.0.0/0` to the firewall address | Deny | `mg-projects` | `ARL-DenyVPCModifications` (routes) |
| POL-07 | Deny `privatelink.*` Private DNS zones outside `arlpsu-network`, and register Private Endpoints in the central zones (DeployIfNotExists) | Deny and DINE | `mg-arlpsu`, `notScopes` `mg-platform` | Route 53 Resolver shared rules |
| POL-08 | Deny everything in `mg-decommissioned` except deletes and reads | Deny | `mg-decommissioned` | None. AWS has no OU for this |
| POL-09 | Require the `Billing Code` tag on subscriptions and resource groups | Audit, then Deny | `mg-projects` | Kion tag rules |
| POL-10 | Activity Log diagnostic setting on every subscription, sending to the `arlpsu-logarchive` workspace | DeployIfNotExists | `mg-arlpsu` | Org trail. Tracked as LOG-05 |
| POL-11 | Deny unencrypted or public storage and database settings (`allowBlobPublicAccess` false, minimum TLS 1.2, and so on) | Deny | `mg-arlpsu` | `ARL-RestrictServices` (RDS) and the S3 public access block |

**POL-02 decided 2026-12-07 (John): assign with `DoNotEnforce`. The assignment carries a system-assigned managed identity with no roles.** Checked in Azure Government: the initiative is `03055927-78bd-4236-86c0-f36125a10dc9`, version 15.20.0, built-in, not deprecated. Four of its 183 policies default to `modify` or `deployIfNotExists` (the Guest Configuration extension on Windows and Linux VMs, and a system-assigned identity on VMs). With enforcement on, they would change VMs in every subscription. `DoNotEnforce` still reports compliance and matches the `arl-hub-sub` assignment (`a58abae8c9d74be0822f451c`). The two local Administrators group parameters have no default, so both are set to `na`, as on `arl-hub-sub`. The deprecated `logAnalyticsWorkspaceIDForVMAgents` is left unset, because the old value points at a workspace LEG-01 deletes. Revisit enforcement if TEN-07 confirms CUI. The first apply failed with `ResourceIdentityRequired`: Azure requires a managed identity on any assignment of this initiative, even in `DoNotEnforce` mode, because four of its policies deploy or modify. The identity is granted no roles, so it cannot change anything. Terraform: `azure/terraform/policy-nist-800-171.tf`. Applied 2026-12-07 and verified live: `DoNotEnforce`, system-assigned identity, no role assignments. Evaluated all five subscriptions on 2026-12-07 (done). `az policy state summarize` showed zeros while `az policy state list` had records, so use `list`.

POL-04 to POL-07 depend on the network design (NET-01). The hub VNet ID, the firewall address, and the `privatelink` zone list come from it. Write them after NET-01 and before KION-02.

**Verify** before writing: which built-in policies exist in Azure Government for each row, and whether the NIST 800-171 initiative is current there. Use built-ins where they exist. Custom definitions go in Terraform.

## Project role: `ARL-ProjectAdmin`

The Azure equivalent of `CT-ProjectAdmin`. A custom role definition, assigned by Kion through a cloud access role named `ProjectAdmin`, so the name matches AWS.

| Part | Design | AWS equivalent |
|---|---|---|
| `Actions` | `*` | `AdministratorAccess` |
| `NotActions`, network | Writes and deletes on `Microsoft.Network/virtualNetworks` (including subnets and peerings), `routeTables`, `virtualNetworkGateways`, `localNetworkGateways`, `connections`, `expressRouteCircuits`, `natGateways`, `virtualHubs`, `vpnGateways`, `azureFirewalls`, `dnsResolvers`, and the virtual network links on Private DNS zones. `subnets/join/action` stays allowed so projects can attach NICs and Private Endpoints. NSGs stay allowed, the way security groups are in AWS | `ARL-DenyVPCModifications` |
| `NotActions`, governance | `Microsoft.Authorization/policyAssignments/*`, `policyExemptions/*`, `policyDefinitions/*`, `policySetDefinitions/*`, `locks/delete`, `roleDefinitions/*`, `denyAssignments/*`, `Microsoft.Insights/diagnosticSettings/delete` | `ARL-Guardrails-Global` (protect logging and roles) |
| Role assignment | Blocked: `roleAssignments/write` and `delete` are in `NotActions`. The original design allowed them with a condition that limited the roles a project admin could grant (Contributor, Reader, and named data-plane roles, never Owner or the roles that manage them). A Kion Azure Role cannot carry a condition, so the decision on 2026-12-06 was to block them | `ARL-Guardrails-Global` (protect `ARL-*` and `CT-*` roles) |
| Not available | Entra ID (app registrations, guests, groups) is not in Azure RBAC at all, so projects cannot create identity providers the way `ARL-RestrictServices` prevents in AWS | `ARL-RestrictServices` (IAM identity providers) |

Each project subscription gets one network resource group, `rg-<project>-network-prod`, built by the platform (see NET-01 for who vends it), with a `CanNotDelete` lock. `ARL-ProjectAdmin` cannot delete the lock, change the VNet, or change routes. Policy (POL-03 to POL-07) is the backstop if a project admin gets a network role some other way.

Where the role is defined (decided 2026-12-06, option a): in Kion, as the Kion Azure Role `ARL-ProjectAdmin`, because Kion cannot attach a role built outside it. The reviewed source is `kion/azure-roles/arl-project-admin.json`, and Kion's copy must match it. The Kion Azure Role has no condition field, so `roleAssignments/write` and `delete` are in `NotActions` and project admins cannot grant any role. Access is granted by Kion cloud access roles. A project that needs a managed identity to hold a data-plane role asks the platform team. Terraform builds only `Kion-RoleDefinition-Writer` (`azure/terraform/kion.tf`), assigned to Kion's service principal at `mg-platform`.

Open questions for KION-07:

- **Answered 2026-12-06 (KION02, details in `../../kion/docs/kion-azure-behavior.md`):** a Kion cloud access role creates its own custom role definition per CAR in each subscription (`CT-Managed_AMGmg-platform_R<id><P|O>_P<project>_ct-role`). It is empty unless a Kion Azure Role is attached. Kion assigns it straight to the user, with no Entra group, after the user links their Azure account in Kion.
- **Answered 2026-12-06:** Kion deploys a custom Kion Azure Role's permissions to that role, but creating the Kion Azure Role and every later sync write role definitions to every subscription Kion sees. Kion's service principal has Reader only on `mg-platform`, so those writes fail on `arlpsu-logarchive`, `arlpsu-network`, and `arlpsu-cloudops` unless it gets `Microsoft.Authorization/roleDefinitions/write` there. A temporary role granting that made the test pass.
- Not tested, and no longer needed under option (a): whether Kion can attach an existing custom role (the Terraform-built `ARL-ProjectAdmin`) instead of making its own copy.
- **Decided 2026-12-06 (John chose option a):** the `ARL-ProjectAdmin` permissions live in a Kion Azure Role, and Kion's service principal holds `Kion-RoleDefinition-Writer` permanently at `mg-platform`. Option (b), assigning a Terraform-built role to Entra groups outside Kion, was rejected because it gives up Kion's per-user role mapping.
- **Residual risk of option (a):** Kion's service principal can edit any custom role definition whose assignable scope is inside `mg-platform`, including `ARL-LogArchive-DiagnosticWriter` (scope: the log archive storage account), which is assigned to the Activity Log policy identity. It cannot assign roles there and cannot act as that identity, and the evidence account has immutability, so the risk is low. An Activity Log alert on role definition writes by Kion's service principal on platform scopes is a separate open item. Kion's Reader on `arlpsu-logarchive` stays so spend reporting covers it.
- **Verify** that a subscription Owner cannot exempt itself from a policy assigned at `mg-arlpsu`. Creating an exemption needs `Microsoft.Authorization/policyAssignments/exempt/action` on the assignment's own scope. Test it in `arl-its-testproject`.
- Whether `ProjectAdmin` alone is enough or projects also need a read-only role (`ViewOnlyAccess` in AWS).

## Kion's own access

Kion's service principal holds standing Owner on `mg-projects`, which is the same model as `cloudtamer-service-role` in every AWS account. Its credential is a client secret held in Kion and in the Terraform state. Planned hardening, tracked as KION-08:

- A Conditional Access policy for workload identities that allows the service principal to sign in only from the Kion egress addresses. **Verify** that Workload Identities Premium is licensed and available in Azure Government.
- Certificate or federated credential instead of a secret, if Kion supports it for Azure Government. **Verify** with Kion.
- An alert on the service principal's sign-ins from any other address, once LOG-04 sends sign-in logs to the workspace.
