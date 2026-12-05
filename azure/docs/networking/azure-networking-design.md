# Azure Government Network Design Proposal

Author: John Tyndall, Cloud Architect, ARL
Last updated: 2026-12-05
Status: Proposal. Nothing in this document has been built.

## 1. Summary

Azure Government is an extension of the ARL unclassified network, built the same way as AWS GovCloud. On-premises, AWS, and Azure are three ARL datacenters, and all three reach each other. Each cloud connects to ARL with a site-to-site IPsec VPN. Traffic between AWS and Azure passes through ARL.

In Azure, a hub VNet holds the VPN Gateway and a pair of Palo Alto VM-Series firewalls. Every project gets its own VNet, peered to the hub, and all of its traffic passes through those firewalls. NETM manages the firewalls through Panorama, the same as in AWS, and controls what moves between datacenters and what reaches the Internet.

The design reuses the AWS concepts wherever Azure allows it. Where Azure forces something different, this document says so, because those are the places operators will trip.

![Azure network architecture](../images/azure-network-architecture.png)

Diagram source: `azure-network-architecture.drawio` in this folder.

## 2. Design decisions

| # | Decision | Requires agreement from |
|---|---|---|
| 1 | Azure is a third ARL datacenter. On-premises, AWS, and Azure all reach each other, subject to firewall policy | NETM, ITS |
| 2 | Palo Alto VM-Series firewalls, managed by NETM through Panorama, active/active across two availability zones | NETM |
| 3 | Hub VNet with peering, not Virtual WAN | Cloud team |
| 4 | Separate Security and Management VNets, mirroring AWS | Cloud team |
| 5 | US Gov Virginia is the only allowed region | Cloud team |
| 6 | No Shared VNet. Every project gets its own VNet | Cloud team |
| 7 | One standard project VNet layout | Cloud team |
| 8 | The cloud team builds project VNets with Terraform, on request | Cloud team, SysAdmins |
| 9 | One central set of Private DNS zones for private endpoints | Cloud team, ARL DNS owner |

Section 5 gives the reasoning for each.

## 3. Terms

| Term | Meaning |
|---|---|
| **VNet** | Virtual Network, Azure's equivalent of an AWS VPC |
| **Subscription** | The Azure billing and access boundary, the equivalent of an AWS account |
| **Peering** | A direct link between two VNets. It is not transitive |
| **UDR** | User-defined route, a custom route table entry. UDRs force traffic through the firewalls |
| **NSG** | Network Security Group, a stateful subnet or NIC-level filter. The equivalent of a security group |
| **VPN Gateway** | Azure's IPsec VPN endpoint. It lives in a subnet that must be named `GatewaySubnet` |
| **ILB** | Internal load balancer. With HA ports, it sends all traffic to whichever firewalls are healthy |
| **CAP** | Cloud Access Point. The network boundary between ARL and the cloud |
| **Security VNet** | The hub. Holds the VPN Gateway, the firewalls, and their load balancers (SCCA VDSS equivalent) |
| **Management VNet** | Holds shared services such as DNS (SCCA VDMS equivalent) |
| **NETM** | The ARL network team. Owns the on-premises VPN firewalls, Panorama, and the cloud firewall policy |

## 4. Where Azure differs from AWS

| Topic | AWS | Azure | Consequence |
|---|---|---|---|
| Hub router | Transit Gateway | No equivalent in a plain hub VNet. Virtual WAN is the managed option | Hub VNet with peering (Section 5.3) |
| Spoke connection | TGW attachment, with a subnet per AZ | VNet peering, with no subnet | No TGW subnets in the address plan |
| Transitivity | TGW routes between all attachments | Peering is not transitive | Spokes reach each other only through the firewalls |
| Route priority | TGW route tables decide | Longest prefix wins, and a peered VNet's own prefix beats a shorter UDR | The gateway subnet needs one route per project (Section 7) |
| Zones | Subnets are per AZ | Subnets span every zone in the region | Project VNets don't need a subnet per zone |
| Reserved IPs | 5 per subnet | 5 per subnet | Same sizing rules |
| Firewall HA | Active/standby. PAN-OS moves ENIs through the AWS API | Active/active behind load balancers, with no HA sync | Failover works differently, and NETM needs to know how (Section 5.2) |
| Shared VPC | RAM shares subnets across accounts | No equivalent. A NIC must be in the same subscription as its VNet | No Shared VNet (Section 5.6) |
| Guardrails | SCPs | Azure Policy plus RBAC | Covered in `../guardrails-and-project-roles.md` |

## 5. Decisions and reasoning

### 5.1 Azure is a third ARL datacenter

On-premises, AWS, and Azure all reach each other, and NETM's firewall policy decides what is actually allowed. That's already how AWS works, and Azure is no different. Projects shouldn't have to care which datacenter a system lives in.

What this takes:

- **Azure side.** Azure's route list toward ARL matches the AWS Transit Gateway spoke route table: 10.0.0.0/8, 128.118.0.0/16, 146.186.0.0/16, 172.16.0.0/12, and 192.168.0.0/16. The ARL network is 10.0.0.0/8. 128.118.0.0/16 and 146.186.0.0/16 are Penn State address space, and 172.16.0.0/12 is typically Penn State wireless. 192.168.0.0/16 is probably there to send all private ranges to ARL. All five stay to keep Azure consistent with AWS, and the VPN request asks NETM to confirm why the four non-10 ranges are routed.
- **AWS side.** No change. AWS already sends 10.0.0.0/8 to the VPN, which covers Azure's 10.252.0.0/16.
- **ARL side.** NETM routes 10.252.0.0/16 into the new tunnel and allows traffic between 10.251.0.0/16 (AWS) and 10.252.0.0/16 (Azure).

Traffic between AWS and Azure crosses ARL's link twice. At current volumes that's fine. If projects start moving large data sets between the clouds, a more direct path becomes worth the cost.

One risk comes with this. Once Azure sends all of 10.0.0.0/8 to ARL, an overlap anywhere in 10/8 becomes a real problem. The old experimental VNets in `arl-hub-sub` use 10.10.0.0/16, which is ARL address space. They aren't connected to anything today and must stay that way until they're removed.

### 5.2 Firewalls: Palo Alto VM-Series, managed by NETM

Azure runs the same firewall as AWS, managed by the same team with the same tools. NETM manages it through Panorama (10.254.254.50) and owns the policy. The firewalls register with Panorama over the VPN, so the VPN comes up before the firewalls.

Azure Firewall was considered. It's managed and needs no patching, but it would give NETM a second policy model and a second toolset. NETM already runs VM-Series through Panorama, so consistency wins.

The design uses two firewalls, `vm-its-fw01` in zone 1 and `vm-its-fw02` in zone 2. Both are active and sit between an internal load balancer and a public load balancer, which is Palo Alto's reference design for Azure. AWS uses a single-AZ active/standby pair because multi-AZ there would have needed API failover or BGP. Azure doesn't have that limitation, so the firewalls get zone redundancy without PAN-OS HA sync.

What NETM needs to know:

- **Failover is the load balancer's health probe, not PAN-OS HA.** When a firewall fails, its open sessions drop and reconnect through the other firewall. AWS keeps sessions through a failover. Azure doesn't.
- **Both firewalls carry traffic all the time.** They need identical policy, which a shared Panorama device group and template stack handles.
- **The load balancers keep each flow on one firewall in both directions.** A route that sends one direction around the ILB breaks the flow as asymmetric. That's the first thing to check when something half-works.

Before the build, three details need confirming against Palo Alto's current Azure guide: the interface layout, how the management interfaces reach Palo Alto's update and licensing services, and how outbound Internet traffic is NATed. Licensing is also open: either existing VM-Series licenses cover Azure, or NETM has to buy them. Licensing doesn't change the design, but nothing gets built without it.

### 5.3 Hub VNet with peering, not Virtual WAN

ARL has a handful of projects and one VPN. Virtual WAN costs more, needs routing intent to insert third-party firewalls, and adds a layer of abstraction the SysAdmins would have to troubleshoot without seeing inside it. A hub VNet is closest to the AWS design and the easiest to explain. The tradeoff is a route table on every project subnet. Terraform builds those, and Azure Policy enforces them.

### 5.4 Separate Security and Management VNets

This matches the Security and Management VPCs in AWS. The Management VNet peers to the hub like any other spoke, and its traffic goes through the firewalls. The separation costs nothing: the DNS forwarding ruleset links directly to each project VNet and doesn't need a peering to the Management VNet.

### 5.5 Region: US Gov Virginia only

US Gov Virginia has three availability zones and is paired with US Gov Texas. Neither Texas nor Arizona has availability zones. Both facts were checked in the ARL tenant on 2026-12-05.

Only `usgovvirginia` is allowed. Nothing is planned for Texas, and geo-redundant storage replicates to the paired region without anything deployed there. Texas gets added when a project has a real disaster recovery requirement.

### 5.6 No Shared VNet

The earlier draft copied the AWS Shared VPC, and Azure can't do that. AWS shares subnets across accounts with RAM, but in Azure a VM's network interface must be in the same subscription as its VNet. A project subscription can't put a VM in a VNet that lives in `arlpsu-network`. Every project gets its own VNet, and 10.252.0.0/18 is held for future platform services.

### 5.7 Standard project VNet

Each project subscription gets the same layout:

| Resource | Name | Detail |
|---|---|---|
| Resource group | `rg-<project>-network` | Owned by the cloud team, with a delete lock |
| VNet | `vnet-<project>` | A /24 from 10.252.64.0/18, peered to the hub |
| Workload subnet | `snet-<project>-workload` | The first /25 |
| Private endpoint subnet | `snet-<project>-privateendpoints` | A /27 from the second /25 |
| Reserved | | The rest of the second /25, held on request for services that need a dedicated subnet (App Service, PostgreSQL Flexible Server, Container Apps) |
| Route table | `rt-<project>` | Default route to the firewalls |

Project admins manage NSGs on their own subnets, the same way they manage security groups in AWS. They can't change the VNet, subnets, routes, or peering. The project role and Azure Policy enforce that.

The hub forwards traffic, and project VNets don't use the hub's VPN Gateway directly. That second setting matters. A project VNet that used the hub's gateway would learn the ARL routes, and because those routes are more specific than the default route, ARL traffic would skip the firewalls.

### 5.8 The cloud team builds project VNets

The cloud team builds project networks with Terraform, from a list of projects in a config file. The process:

1. Kion creates the project subscription.
2. The project requests a network through a ticket.
3. The cloud team adds the project to the config file, records its /24 in `azure-ip-allocations.md`, and runs Terraform.
4. Terraform builds the resource group, lock, VNet, subnets, route table, both sides of the peering, the DNS link, and the project's route on the gateway subnet.

The network is a security control, so its changes go through reviewed source control. Peering also needs write access to the hub, and Kion has no business in `arlpsu-network`. Once the manual process works, Kion can trigger it.

### 5.9 Central Private DNS

All `privatelink` zones live in one place: resource group `rg-its-dns` in `arlpsu-network`, linked to the hub and the Management VNet. Azure Policy blocks project-created `privatelink` zones and registers every new private endpoint in the central zones automatically. Projects get working DNS for private endpoints without touching DNS. `arl-hub-sub` shows the alternative: dozens of per-project zones linked to whatever VNet happened to exist.

Starter zones use Microsoft's Azure Government zone names. Others are added on request.

| Service | Zone |
|---|---|
| Storage blob | `privatelink.blob.core.usgovcloudapi.net` |
| Storage file | `privatelink.file.core.usgovcloudapi.net` |
| Storage queue | `privatelink.queue.core.usgovcloudapi.net` |
| Storage table | `privatelink.table.core.usgovcloudapi.net` |
| Data Lake Gen2 | `privatelink.dfs.core.usgovcloudapi.net` |
| Key Vault | `privatelink.vaultcore.usgovcloudapi.net` |
| Azure SQL Database | `privatelink.database.usgovcloudapi.net` |
| PostgreSQL Flexible Server | `privatelink.postgres.database.usgovcloudapi.net` |
| MySQL Flexible Server | `privatelink.mysql.database.usgovcloudapi.net` |
| Container Registry | `privatelink.azurecr.us` |
| App Service and Functions | `privatelink.azurewebsites.us` |
| Foundry Tools, including Azure OpenAI | `privatelink.cognitiveservices.azure.us` |
| Service Bus and Event Hubs | `privatelink.servicebus.usgovcloudapi.net` |
| Automation | `privatelink.azure-automation.us` |
| Azure Monitor Private Link Scope | `privatelink.monitor.azure.us`, `privatelink.adx.monitor.azure.us`, `privatelink.oms.opinsights.azure.us`, `privatelink.ods.opinsights.azure.us`, `privatelink.agentsvc.azure-automation.us` |

Azure Government has no separate Azure OpenAI zone. OpenAI uses the Foundry Tools zone.

## 6. IP addressing

Azure has 10.252.0.0/16, separate from AWS GovCloud's 10.251.0.0/16. A VNet's first address range can't be changed after creation (more ranges can be added), so these allocations are settled before anything is built.

| Range | Use |
|---|---|
| 10.252.0.0/18 | Held for future platform services. Nothing built |
| 10.252.64.0/18 | Project VNets, one /24 each, 10.252.64.0 through 10.252.127.0 |
| 10.252.128.0/18 | Future project VNets, 10.252.128.0 through 10.252.191.0 |
| 10.252.192.0/18 | ITS VNets |
| 10.252.253.0/24 | `vnet-its-security` (hub) |
| 10.252.254.0/24 | `vnet-its-management` |
| 10.252.255.0/24 | Unassigned. AWS uses this slot for the Kion VPC, and Kion runs in AWS |

Platform subnets:

| VNet | Subnet | CIDR | Use |
|---|---|---|---|
| `vnet-its-security` | `GatewaySubnet` | 10.252.253.0/27 | VPN Gateway. Azure requires this name |
| | `snet-its-security-mgmt` | 10.252.253.32/27 | Firewall management interfaces (Panorama) |
| | (unallocated) | 10.252.253.64/27 | Was the HA sync subnet. The Azure design doesn't need it |
| | `snet-its-security-public` | 10.252.253.96/27 | Firewall untrust interfaces, behind `lbe-its-security` |
| | `snet-its-security-private` | 10.252.253.128/27 | Firewall trust interfaces. The `lbi-its-security` frontend is 10.252.253.132 |
| | (unallocated) | 10.252.253.160/27 and 10.252.253.192/26 | |
| `vnet-its-management` | `snet-its-management-dns-inbound` | 10.252.254.0/28 | DNS resolver inbound endpoint, 10.252.254.4. ARL DNS forwards here |
| | `snet-its-management-dns-outbound` | 10.252.254.16/28 | DNS resolver outbound endpoint |
| | `snet-its-management` | 10.252.254.128/25 | Management servers |
| | (unallocated) | 10.252.254.32/27 and 10.252.254.64/26 | |

The ILB frontend is 10.252.253.132 because Azure reserves the first four addresses in every subnet. The address is fixed, so every project route table points at it.

## 7. Routing

| Route table | Attached to | Routes |
|---|---|---|
| `rt-its-gateway` | `GatewaySubnet` | One route per project /24, plus one for the Management VNet, each to 10.252.253.132 |
| `rt-<project>` | Every subnet in a project VNet | `0.0.0.0/0` to 10.252.253.132 |
| `rt-its-management` | Management VNet subnets | `0.0.0.0/0` to 10.252.253.132 |

The gateway subnet needs one route per project because Azure always prefers the more specific route. A peered project VNet's /24 beats a summary like 10.252.64.0/18, so a summary route would let ARL traffic go straight to the project without passing the firewalls. A /24 UDR does win over the /24 peering route. Terraform adds each project's route when it builds the VNet, so nobody maintains this by hand.

The firewall subnets need no UDRs. They're in the hub, so they learn the ARL routes from the VPN Gateway and the project routes from peering. Panorama reaches the firewall management interfaces directly, without passing through the firewalls, the same as in AWS.

### Packet walk: ARL to a project

1. A packet from ARL arrives over the IPsec tunnel at `vgw-its-security`.
2. `rt-its-gateway` sends the project's /24 to 10.252.253.132.
3. `lbi-its-security` picks a healthy firewall. The firewall allows or denies the packet and forwards it to the project VNet over peering.
4. The reply follows the project's default route back to the ILB, which returns it to the same firewall.

### Packet walk: Azure to AWS

1. A packet for 10.251.x.x follows the project's default route to the ILB and a firewall.
2. The firewall allows it and sends it to the VPN Gateway, which sends 10.0.0.0/8 to ARL.
3. ARL's VPN firewalls route it into the AWS tunnel. The AWS Transit Gateway sends it through the AWS firewalls to the destination VPC.

### Packet walk: inbound from the Internet

1. A packet for a published service reaches a public IP on `lbe-its-security`.
2. The load balancer forwards it to a firewall's public interface. The firewall translates it to the service's private address and port.
3. If allowed, it leaves the firewall's private interface and reaches the project VNet over peering.

## 8. VPN to ARL

| Item | Detail |
|---|---|
| Azure side | `vgw-its-security`, a zone-redundant, route-based VPN Gateway in `GatewaySubnet` |
| ARL side | ARL site-to-site VPN firewalls, owned by NETM |
| Local network gateway | `lgw-its-arl`, with the ARL routes in Section 5.1 |
| Connection | `con-its-arl` |
| Routing | Static routes, as in AWS. ARL doesn't run BGP, so the Azure gateway doesn't either unless NETM wants it |
| Failover | Tunnel monitor on the ARL firewall, as in AWS |

NETM receives a request once the gateway exists and has its public IP. The request covers the Azure gateway's public IP, the Azure range (10.252.0.0/16), the IKE/IPsec parameters, a pre-shared key delivered out of band, and the route and policy change that lets AWS and Azure reach each other. It also asks why the four non-10 ranges in Section 5.1 are routed to ARL, so the list on `lgw-its-arl` is confirmed before the build.

## 9. Guardrails

The policy baseline and the project role are in `../guardrails-and-project-roles.md`. This design supplies the network policy values:

| Policy | Value |
|---|---|
| Allowed locations | `usgovvirginia` |
| Peering only to the hub | `/subscriptions/ddee1796-d605-49dc-bbcb-6dd5f3f492dc/resourceGroups/rg-its-network/providers/Microsoft.Network/virtualNetworks/vnet-its-security` |
| Default route to the firewalls | Next hop type `VirtualAppliance`, address 10.252.253.132 |
| Central Private DNS | The zones in Section 5.9, in `rg-its-dns` |

The names and addresses are fixed by this design, so the policies can be written and tested before the network exists.

## 10. DNS

Azure's built-in DNS (168.63.129.16) resolves Azure names, plus the central `privatelink` zones for any VNet linked to them.

- **Azure resolving ARL names.** `dnspr-its` in the Management VNet forwards `arl.psu.edu` and `10.in-addr.arpa` to the ARL DNS servers through a forwarding ruleset (`dnsfrs-its`) linked to every project VNet. This matches the Route 53 Resolver rules in AWS.
- **ARL resolving Azure private endpoints.** ARL DNS needs conditional forwarders to the inbound endpoint at 10.252.254.4. Per Microsoft, the forwarders cover the public service domains (for example `blob.core.usgovcloudapi.net`), not the `privatelink` zones, so the normal names resolve to the private endpoint. This is a request to ARL's DNS owner.
- **AWS resolving Azure private endpoints.** Not planned. If an AWS system needs an Azure private endpoint, Route 53 rules for that service get added then.

## 11. Existing resources

`arl-hub-sub` holds experimental networking from before this design: an unused VPN gateway that bills hourly, VNets in 10.252.0.0/18, 10.252.192.0/18, and 10.10.0.0/16, and many per-project `privatelink` zones. None of it carries forward. It stays disconnected from the new hub and is removed after the logging and policy it still holds have moved.

## 12. Open items

| Item | Owner |
|---|---|
| VM-Series licensing for Azure | NETM |
| Why 128.118.0.0/16, 146.186.0.0/16, 172.16.0.0/12, and 192.168.0.0/16 are routed to ARL, asked in the VPN request (Section 8) | NETM |
| Firewall interface layout, management access, and outbound NAT, checked against Palo Alto's Azure guide | Cloud team |
| VPN Gateway zone-redundant options and DNS Private Resolver availability in US Gov Virginia | Cloud team |
| Route table behavior on `GatewaySubnet` and the DNS resolver subnets | Cloud team |
| Allowed locations policy handling of global resources | Cloud team |

## 13. Verified

| Item | How | Date |
|---|---|---|
| US Gov Virginia has three availability zones and pairs with US Gov Texas. Texas and Arizona have none | `az account list-locations` in the ARL tenant | 2026-12-05 |
| Azure Government `privatelink` zone names | Microsoft Learn, "Azure Private Endpoint private DNS zone values," Government section | 2026-12-05 |
| Resource name prefixes (`lbi`, `lbe`, `vgw`, `lgw`, `con`, `dnspr`, `dnsfrs`, `pip`, `rt`, `peer`, `pep`) | Microsoft Learn, Cloud Adoption Framework abbreviation list | 2026-12-05 |
| AWS already routes 10.0.0.0/8 to ARL over the VPN | AWS design, `aws/govcloud/docs/networking/images/arl-aws-networking-design.png` | 2026-12-05 |
| The AWS Transit Gateway spoke route table sends 10.0.0.0/8, 128.118.0.0/16, 146.186.0.0/16, 172.16.0.0/12, and 192.168.0.0/16 to the VPN | Read live during IT-232902 (`tickets/it-232902.md`) | 2026-12-03 |
| The ARL network is 10.0.0.0/8. 128.118.0.0/16 and 146.186.0.0/16 are Penn State address space | John Tyndall | 2026-12-05 |

## 14. Future work

- ExpressRoute in place of the VPN, if bandwidth requires it.
- A more direct path between AWS and Azure, if traffic between them grows.
- A second region, when a project needs disaster recovery.

## 15. References

- AWS design: `aws/govcloud/docs/networking/networking-design.md`
- AWS allocations: `aws/govcloud/docs/networking/aws-ip-allocations.md`
- Azure allocations: `azure-ip-allocations.md`
- Guardrails and project roles: `../guardrails-and-project-roles.md`
- Naming: `../naming-and-tagging.md`
- Build steps: `../admin-guide/azure-network-implementation.md`
