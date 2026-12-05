# Azure IP Allocations

Last updated: 2026-12-05

The NET01 proposal (`azure-networking-design.md`, Section 6) replaces the table below once approved: no Shared VNet, no HA sync subnet, and names that follow `../naming-and-tagging.md`. The table below is the PLAN. It does not match what is deployed. See "As found" at the bottom. Azure reserves 5 addresses in every subnet. The block 10.252.0.0/16 does not overlap AWS GovCloud (10.251.0.0/16).

| VNet | VNet CIDR | Subnet | Subnet CIDR | Notes |
|---|---|---|---|---|
| **its-shared-vnet** | **10.252.0.0/18** | | | **Shared VNet in the arlpsu-network subscription.** Hosts shared subnets for projects not requiring VNet-level isolation |
| **its-security-vnet** | **10.252.253.0/24** | | | **Security VNet in the arlpsu-network subscription** (subnet plan is a proposal, pending firewall decision) |
| | | GatewaySubnet | 10.252.253.0/27 | VPN Gateway. Name is required by Azure |
| | | its-security-mgmt-subnet | 10.252.253.32/27 | Firewall management interfaces |
| | | its-security-fwha-subnet | 10.252.253.64/27 | Firewall HA sync (VM-Series only) |
| | | its-security-public-subnet | 10.252.253.96/27 | Firewall Internet-facing interfaces |
| | | its-security-private-subnet | 10.252.253.128/27 | Firewall internal interfaces and ILB frontend |
| | | AzureFirewallSubnet | 10.252.253.192/26 | Only if Azure Firewall is chosen. Must be /26 or larger. Name is required |
| **its-management-vnet** | **10.252.254.0/24** | | | **Management VNet in the arlpsu-network subscription** |
| | | its-management-dns-inbound-subnet | 10.252.254.0/28 | DNS Private Resolver inbound endpoint (/28 minimum) |
| | | its-management-dns-outbound-subnet | 10.252.254.16/28 | DNS Private Resolver outbound endpoint (/28 minimum) |
| | | its-management-subnet | 10.252.254.128/25 | Management servers |
| | | \<unallocated\> | 10.252.254.32/27 and 10.252.254.64/26 | Unallocated |

Project VNets (10.252.64.0/18) are allocated as subscriptions are onboarded. Record each one here as `<project>-vnet`, a /24, with the Kion project name in the notes.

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
