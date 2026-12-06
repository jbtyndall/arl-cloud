# Azure IP Allocations

Last updated: 2026-12-05

This is the PLAN from the NET01 proposal (`azure-networking-design.md`, Section 6), pending approval. Nothing in it is built. It does not match what is deployed in `arl-hub-sub`. See "As found" at the bottom. Azure reserves 5 addresses in every subnet. The block 10.252.0.0/16 does not overlap AWS GovCloud (10.251.0.0/16).

| VNet | Subscription | VNet CIDR | Subnet | Subnet CIDR | Notes |
|---|---|---|---|---|---|
| **vnet-arlpsu-security** | `arlpsu-network` | **10.252.253.0/24** | | | **The hub.** Gateway, firewalls, load balancers, and DNS resolver. No servers |
| | | | GatewaySubnet | 10.252.253.0/27 | VPN Gateway. Name is required by Azure |
| | | | snet-arlpsu-security-mgmt | 10.252.253.32/27 | Firewall management interfaces |
| | | | \<unallocated\> | 10.252.253.64/27 | Was the HA sync subnet. Not needed in Azure |
| | | | snet-arlpsu-security-public | 10.252.253.96/27 | Firewall Internet-facing interfaces, behind `lbe-arlpsu-security` |
| | | | snet-arlpsu-security-private | 10.252.253.128/27 | Firewall internal interfaces. `lbi-arlpsu-security` frontend 10.252.253.132 |
| | | | snet-arlpsu-security-dns-inbound | 10.252.253.160/28 | DNS Private Resolver inbound endpoint, static IP 10.252.253.164 |
| | | | snet-arlpsu-security-dns-outbound | 10.252.253.176/28 | DNS Private Resolver outbound endpoint |
| | | | \<unallocated\> | 10.252.253.192/26 | |
| **vnet-its-infrastructure** | `arl-its-infrastructure` | **10.252.192.0/22** | | | **ITS workloads** (example project). From the ITS block 10.252.192.0/18 |
| | | | snet-its-infrastructure-workload | 10.252.192.0/23 | Servers |
| | | | snet-its-infrastructure-privateendpoints | 10.252.194.0/27 | Private endpoints |
| | | | \<reserved\> | 10.252.194.32 through 10.252.195.255 | Dedicated subnets on request |
| **vnet-div-project** | `arl-div-project` | **10.252.64.0/24** | | | **Standard project** (example). From the project block 10.252.64.0/18 |
| | | | snet-div-project-workload | 10.252.64.0/25 | Servers |
| | | | snet-div-project-privateendpoints | 10.252.64.128/27 | Private endpoints |
| | | | \<reserved\> | 10.252.64.160 through 10.252.64.255 | Dedicated subnets on request |

| Range | Use |
|---|---|
| 10.252.0.0/18 | Held for future platform services |
| 10.252.64.0/18 | Project VNets, one /24 each |
| 10.252.128.0/18 | Future project VNets |
| 10.252.192.0/18 | ITS VNets |
| 10.252.253.0/24 | `vnet-arlpsu-security` |
| 10.252.254.0/24 | Unassigned. Held for the platform |
| 10.252.255.0/24 | Unassigned. AWS uses this slot for the Kion VPC |

Project VNets are allocated as subscriptions are onboarded. Record each one here as `vnet-<project>`, where `<project>` is the subscription name without `arl-`, with the Kion project name in the notes.

## As found (2026-12-01, read-only inventory of arl-hub-sub)

John says most of this was experimentation. Nothing here has been confirmed as production or approved for deletion. Nothing has been changed.

| VNet | Resource group | CIDR | Subnets | Notes |
|---|---|---|---|---|
| vnet-its-shared-prod | rg-its-shared-prod-network | 10.252.0.0/18 | GatewaySubnet 10.252.0.96/27, AzureFirewallSubnet 10.252.1.0/26, aadds-subnet 10.252.2.0/24 | DNS servers 10.252.2.4 and 10.252.2.5. Holds the VPN gateway. No peerings. Matches the planned Shared VNet range |
| vnet-its-infra-prod | rg-its-infra-prod-network | 10.252.192.0/18 | snet-aadds 10.252.192.0/24 | The whole ITS /18 as one VNet. Conflicts with separate Security and Management /24 VNets. No peerings |
| vnet-shared-prod-usgovvirginia | rg-shared-prod-usgovvirginia-network | 10.10.0.0/23 | GatewaySubnet, AzureFirewallSubnet | Outside the 10.252.0.0/16 plan. Hub for the 10.10.x network. Peered to the AVD and shared-services VNets |
| vnet-shared-prod-usgovvirginia-shared | rg-shared-prod-usgovvirginia-sharedsvc | 10.10.2.0/23 | compute 10.10.2.0/26, privateEndpoints 10.10.3.0/25 | Route table `route-shared-prod-usgovvirginia-compute` |
| vnet-avd-prod-usgovvirginia | rg-avd-prod-usgovvirginia-network | 10.10.6.0/24 | compute 10.10.6.128/26, privateEndpoints 10.10.6.0/26 | Route table `route-avd-prod-usgovvirginia-compute` |

Other findings:

- VPN gateway `gw-its-shared-prod`: VpnGw1AZ, Generation1, RouteBased, active-active, **BGP enabled**, provisioned. It has no connections and no local network gateways, so no tunnel exists. It has three IP configurations, which is unusual for active-active. Three Standard public IPs exist (`pip-gw-its-shared-prod1`, `pip-gw-its-shared-prod2`, `pip-its-shared-uservpn`).
- No Azure Firewall or firewall VMs were found. The CLI needed the `azure-firewall` extension to list Azure Firewalls, so that check is incomplete. No VMs were listed.
- Many Private DNS zones (`privatelink.*`) and private endpoints, linked to the 10.10.x VNets only.
- Policy at subscription scope: NIST SP 800-171 Rev. 2, plus Defender for Cloud defaults. Only the Tenant Root Group exists as a management group.
- One resource lock (Azure Backup, on a storage account in the AVD shared services group).
- `rg-terraform-01` and `rg_kionExport` exist. Their contents have not been inspected.
- Not checked: whether 10.10.0.0/16 overlaps any ARL on-premises range.
