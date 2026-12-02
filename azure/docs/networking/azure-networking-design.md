# Azure Networking Design

Last updated: 2026-12-02

Status: DRAFT. This is a plan, and existing resources in arl-hub-sub differ from it (see azure-ip-allocations.md, "As found"). Hub topology and firewall are undecided (Section 5). Items marked **Verify** have not been checked against Azure Government documentation or a live tenant.

## 1. Overview

This design extends the ARL unclassified enterprise network (NetU) into Azure Government to provide private networking for Azure projects. It mirrors the AWS GovCloud design (`aws/govcloud/docs/networking/networking-design.md`) so that operators see the same concepts in both clouds: a central hub, spokes for projects, a security stack that inspects traffic, and a management stack for shared services.

## 2. Definitions and acronyms

| Term | Meaning |
|---|---|
| **VNet** | Virtual Network, the Azure equivalent of an AWS VPC |
| **Subscription** | The Azure billing and access boundary, the equivalent of an AWS account |
| **Peering** | A direct link between two VNets. It is not transitive |
| **UDR** | User-defined route, a custom route table entry. Used to force traffic through the firewalls |
| **NSG** | Network Security Group, a stateful subnet or NIC-level packet filter |
| **VPN Gateway** | Azure's IPsec VPN endpoint, hosted in a subnet named `GatewaySubnet` |
| **CAP** | Cloud Access Point. The network boundary between ARL and the cloud |
| **Security VNet** | Hosts firewalls and traffic inspection (SCCA VDSS equivalent) |
| **Management VNet** | Hosts shared managed services such as DNS, authentication, and patching (SCCA VDMS equivalent) |
| **NETM** | The ARL network team that owns the on-premises VPN firewalls |

## 3. How Azure differs from the AWS design

| Topic | AWS | Azure | Impact |
|---|---|---|---|
| Hub router | Transit Gateway | No equivalent in a plain hub VNet. Virtual WAN is the managed option | Biggest design choice (Section 5) |
| Spoke connection | TGW attachment, needs a subnet per AZ | VNet peering, needs no subnet | No `tgw-subnet` rows in the allocation table |
| Transitivity | TGW routes between all attachments | Peering is not transitive | Spokes reach each other only through a firewall, using UDRs |
| Zones | Subnets are per AZ | Subnets span all zones in the region | Project VNets do not need one subnet per AZ |
| Reserved IPs | 5 per subnet | 5 per subnet (network, gateway, 2 DNS, broadcast) | Same sizing rules |
| Firewall HA | PAN-OS calls the AWS API to move ENIs | Internal Load Balancer with HA ports in front of the firewalls | Different failover mechanism and different troubleshooting |
| Guardrails | SCPs | Azure Policy plus RBAC | See Section 9 |
| Region scope | One region (GovCloud US-West) | Choose from US Gov Virginia, Arizona, Texas. **Verify** current availability and services | Open question, see NET-00 and NET-01 in the step tracker |

## 4. Conceptual design

A hub holds the Security VNet and the VPN Gateway. Every project VNet peers to the hub. A site-to-site IPsec VPN connects the hub to the ARL network. Traffic between spokes, between ARL and spokes, and from spokes to the Internet is forced through the firewalls in the Security VNet using UDRs on every spoke subnet (default route `0.0.0.0/0` with the firewall as next hop). Outbound Internet traffic leaves through a public IP on the firewalls. Inbound Internet traffic arrives at a public load balancer or Application Gateway in front of the firewalls, which apply destination NAT.

There is no direct ARL to Azure circuit yet. Connectivity is a site-to-site IPsec VPN, the same as AWS. NETM owns the ARL end (Section 8).

## 5. Decisions needed

### 5.1 Hub topology

| Option | For | Against |
|---|---|---|
| **Hub VNet with peering (recommended)** | Closest to the AWS design. Full control of firewall insertion. Cheapest. Easy to explain to a SysAdmin | You maintain UDRs on every spoke subnet. Policy should enforce them |
| **Virtual WAN** | Managed routing, closer to the TGW model | Costs more. Firewall insertion needs routing intent and supported security appliances. **Verify** Government region support. More abstraction to troubleshoot |

Recommendation: hub VNet with peering. ARL has a handful of spokes and one VPN, which does not justify Virtual WAN.

### 5.2 Firewall

| Option | For | Against |
|---|---|---|
| **Palo Alto VM-Series** | Same policy model, skills, and tooling as AWS. Layer 7 inspection already proven in the ARL design | You patch, license, and HA-test it. Needs an ILB design and Azure-specific bootstrap |
| **Azure Firewall** | Managed, no patching. Native logging to Log Analytics | Different toolset and policy model. Layer 7 features depend on the SKU. **Verify** Government feature parity |

Panorama (10.254.254.50) already manages the AWS VM-Series firewalls, and NETM is expected to manage Azure firewalls the same way. That favors VM-Series. The firewalls must reach Panorama over the VPN to register, so the VPN has to be up first. Final decision is NET-01.

### 5.3 Region and zone

Primary region is US Gov Virginia (US-only). Mirror the single-region AWS approach. Decide whether the firewall pair spans zones. The AWS design used a single AZ for simplicity.

### 5.4 Review findings to settle in NET-01

From the 2026-12-02 architecture review. None verified against Azure Government documentation yet.

- **The Shared VNet does not work like the AWS Shared VPC.** AWS shares subnets across accounts with RAM. Azure has no equivalent: a NIC must be in the same subscription as its VNet. A project subscription cannot put VMs in a VNet in `arlpsu-network`. Drop the Shared VNet, or redefine 10.252.0.0/18 as space for platform services only. Every project gets its own spoke.
- **Private DNS for Private Endpoints is missing.** Put the `privatelink.*` zones in `arlpsu-network`, linked to the hub and the resolver VNet. Policy POL-07 denies project-made `privatelink` zones and registers endpoints centrally. ARL DNS needs conditional forwarders for those zones to the Private Resolver inbound endpoint. That is a NETM or DNS ticket nobody has drafted. `arl-hub-sub` already shows the mess per-project zones make.
- **Zones.** The AWS single-AZ firewall pair was a workaround: multi-AZ needed API failover or BGP. Azure does not have that limit. Palo Alto's Azure reference design is a load balancer sandwich (internal load balancer with HA ports) across zones, active/active, without PAN-OS HA sync. That probably removes `its-security-fwha-subnet`. Read Palo Alto's current Azure Transit VNet guide before finalizing subnets.
- **Project subnets.** One /25 workload subnet is thin. Delegated subnets (App Service, SQL Managed Instance, Container Apps, PostgreSQL Flexible Server) and Private Endpoint subnets each need their own. Keep the /24 and plan two or three subnets.
- **Who vends project VNets.** Terraform from the platform, Kion, or a request process. Each project subscription gets `rg-<project>-network-prod`, owned by the platform with a `CanNotDelete` lock (see `../guardrails-and-project-roles.md`).
- **Inputs for policy.** NET-01 must produce the hub VNet ID, the firewall next-hop address, and the `privatelink` zone list for POL-04, POL-06, and POL-07.
- **Azure to AWS traffic** goes Azure VPN, ARL, AWS VPN. Decide whether that is allowed before a project asks.
- **The legacy VPN gateway in `arl-hub-sub`** has no tunnel and costs money every hour. It goes in LEG-01, last.
- **Region.** Confirm US Gov Virginia has availability zones and every service in the design (Private Resolver, the VM-Series sizes, zone-redundant load balancer and public IPs). Pick the paired region for POL-01.

## 6. IP allocation

The 10.252.0.0/16 block is allocated to Azure. It is separate from 10.251.0.0/16 (AWS GovCloud West). The primary address space of a VNet cannot be changed once created, but more address spaces can be added.

| VNet | IP range | Notes |
|---|---|---|
| **Shared VNet** | 10.252.0.0/18 | Hosts shared subnets for projects that do not need VNet-level isolation |
| **Project VNets** | 10.252.64.0/18 | Each subscription needing its own VNet gets a /24 from 10.252.64.0 through 10.252.127.0 |
| **Project VNets (future)** | 10.252.128.0/18 | Reserved. /24s from 10.252.128.0 through 10.252.191.0 |
| **ITS VNets** | 10.252.192.0/18 | Reserved for ITS VNets |
| -- ITS Security VNet | 10.252.253.0/24 | Hosts firewalls and network security infrastructure |
| -- ITS Management VNet | 10.252.254.0/24 | Hosts management infrastructure |

The AWS design also has an ITS Kion VNet at 10.251.255.0/24. Kion is hosted in AWS, so no Azure equivalent is planned. 10.252.255.0/24 stays unassigned.

Detailed subnet allocations are in `azure-ip-allocations.md`.

## 7. Logical design

### Sample packet walk: outbound from a spoke

1. A packet to a public or ARL address leaves a spoke subnet.
2. The subnet UDR sends `0.0.0.0/0` to the firewall (ILB frontend IP, or Azure Firewall private IP).
3. The firewall permits or denies it. If permitted, it leaves through the firewall public IP (Internet) or to the VPN Gateway (ARL).

### Sample packet walk: ARL to a spoke

1. A packet arrives from ARL through the IPsec tunnel on the VPN Gateway.
2. A route table on `GatewaySubnet` sends spoke prefixes (10.252.0.0/16) to the firewall.
3. The firewall permits or denies it, then forwards it to the peered spoke.

### Sample packet walk: inbound from the Internet

1. A packet to an Internet-exposed service reaches the public load balancer or Application Gateway.
2. It forwards to the firewall public interface. The firewall applies destination NAT to the private service IP and port.
3. If permitted, it leaves the private interface and reaches the spoke through peering.

A diagram will be added to `images/` once Section 5 is decided.

## 8. Connectivity to ARL (site-to-site VPN)

| Item | Detail |
|---|---|
| Azure side | VPN Gateway in the Security VNet (or hub) `GatewaySubnet`, a /27 or larger. **Verify** the SKU and zone-redundant options in Azure Government |
| ARL side | ARL S2S VPN firewalls, owned by NETM |
| Routing | Static routes, as in AWS. ARL has not implemented BGP. Azure can run BGP, but do not enable it unless NETM agrees |
| Failover | Tunnel monitor on the ARL firewall, as in AWS |
| Ticket | NETM needs the Azure gateway public IP, the Azure prefix (10.252.0.0/16), the pre-shared key delivered securely, and the IKE/IPsec parameters. Draft in NET-05 of the step tracker |

## 9. Project VNet design and guardrails

### Typical project VNet

One VNet per subscription, one /24 from 10.252.64.0/18, peered to the hub, with a route table forcing `0.0.0.0/0` to the firewall. Because subnets span zones, the default is a single /25 workload subnet with the second /25 held in reserve. Optionally, Private Endpoints provide private access to Azure PaaS services.

### Guardrails (SCP equivalent)

Moved to `../guardrails-and-project-roles.md`: the policy baseline (POL IDs) and the project role `ARL-ProjectAdmin`, which mirrors Kion's `CT-ProjectAdmin` in AWS. The network-dependent policies (peering, routes, Private DNS) need the hub VNet ID, firewall address, and zone list from NET-01.

## 10. DNS

Azure-provided DNS (168.63.129.16) resolves Azure names. To resolve ARL names (`arl.psu.edu`, `10.in-addr.arpa`), the Management VNet hosts an Azure DNS Private Resolver with an outbound endpoint and a forwarding ruleset linked to every project VNet. This mirrors the Route 53 Resolver design in AWS. ARL DNS resolvers must be reachable over the VPN. **Verify** Private Resolver availability in Azure Government.

## 11. Future roadmap

- Replace the VPN with ExpressRoute if bandwidth requires it.
- Add a second region if projects need it.

## 12. References

- AWS design: `aws/govcloud/docs/networking/networking-design.md`
- AWS allocations: `aws/govcloud/docs/networking/aws-ip-allocations.md`
- Implementation steps: `../admin-guide/azure-network-implementation.md`
