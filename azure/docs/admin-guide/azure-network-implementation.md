# Azure Network Implementation: Step Tracker

Last updated: 2026-12-05

This is the working guide for building the Azure network step by step. Each step lists what to do, what to record, and how to check it. Mark a step done only after it is verified. Design is in `../networking/azure-networking-design.md`. The overall Azure checklist is `../build-checklist.md`. This file is the detail for its NET category.

## Status

| ID | Description | Status |
|---|---|---|
| NET-00 | Gather tenant, subscription, and compliance facts | In progress |
| NET-01 | Decide hub topology, firewall, region, zones, Private DNS, and who vends project VNets | In progress |
| NET-02 | Sign in from the command line | Done |
| NET-03 | Management group and subscription layout | Done |
| NET-04 | Create the Security and Management VNets | Not started |
| NET-05 | Deploy the VPN Gateway and submit the NETM ticket | Not started |
| NET-06 | Deploy the firewalls and route tables | Not started |
| NET-07 | DNS Private Resolver | Not started |
| NET-08 | Azure Policy guardrails | Not started |
| NET-09 | First project spoke and end-to-end test | Not started |
| NET-10 | Kion integration | Not started |

## NET-00: Facts to gather

Record the answers in `../tenant-and-subscriptions.md` (create it when the first answers arrive).

Answered:

- Azure Government tenant: ID, primary domain, and initial domain recorded.
- Entra ID is synced from ARL on-premises identity.
- Regions: US only, US Gov Virginia primary.
- Panorama manages the AWS firewalls (10.254.254.50). NETM is expected to manage Azure firewalls the same way.
- The NETM ticket is free form. No template.
- Kion is not connected to Azure yet (NET-10).

- Break-glass account exists (YubiKey in the safe). Day-to-day `ss.` accounts are PIM-eligible for Global Administrator and use Authenticator. Details are in `../tenant-and-subscriptions.md`.

Still open:

- Subscriptions that exist today, their owners, and the billing arrangement (EA, CSP, or other).
- Is the environment CUI-bearing?

## NET-01: Decisions

Resolve Section 5 of the design: hub topology, firewall, region, and zone approach. Record each choice and the reason in the design doc.

2026-12-05: proposal and diagram written in Section 5 of the design doc. John decided the firewall (VM-Series, run by NETM through Panorama) and that on-premises, AWS, and Azure all reach each other. The rest awaits his approval. Open: VM-Series licensing, and whether ARL uses 10.10.0.0/16 (NET-00).

## NET-05: NETM ticket (draft)

> **Subject:** New site-to-site IPsec VPN to Azure Government
>
> We are extending the ARL unclassified network into Azure Government, mirroring the AWS GovCloud VPN. Please build a site-to-site IPsec VPN on the ARL S2S VPN firewalls.
>
> - Remote prefix to route to the tunnel: 10.252.0.0/16 (static route)
> - Azure peer public IP: *to be supplied after the VPN Gateway is created*
> - Azure BGP: not used
> - Local prefixes Azure needs to reach: *list ARL prefixes, including DNS resolver subnets*
> - IKE/IPsec parameters: *to be supplied from the Azure VPN Gateway policy*
> - Pre-shared key: will be delivered out of band, not in this ticket
> - Tunnel monitor failover, same as the AWS tunnel
> - Firewall rules: *to be defined*

The ticket cannot be finalized until the VPN Gateway has a public IP, which happens in NET-05.
