# AWS Cost Trend, Nov 2025 to Nov 2026

Last updated: 2026-12-19

Prepared in response to IT-186851 (Ginger MacRae, 2025-12-18), which asked whether AWS usage is declining and noted that ITS infrastructure cost about twice what the projects did.

## Summary

- Usage is not declining. Total monthly spend rose from $9.3K (Nov 2025) to $139K (Nov 2026).
- Almost all of the increase is two new GIDS accounts (Basecamp and Nimbus), about $128K in Nov 2026. Bedrock Claude models and EC2 account for most of it.
- Research project spend, excluding the two GIDS accounts, is flat at about $3K per month. Closed accounts were replaced by new, smaller ones. Billing accounts went from about 16 to about 21.
- The invoice in IT-186851 is GovCloud, as the ticket said. About 95% of Nov 2026 spend is in `us-gov-*` regions.
- The "ITS infrastructure" line on that invoice ($6.4K in Nov 2025) is not all infrastructure. Using the definition below, shared infrastructure is about $2.6K per month. The rest of ITS spend runs other ITS production services (Exchange, Rancher, Splunk, and others), and the ITS sandbox and test accounts.

## Monthly total

| Month | Total | Billing accounts (over $0.50) |
|---|---|---|
| 2025-11 | $9,346 | 16 |
| 2025-12 | $9,623 | 15 |
| 2026-01 | $9,948 | 16 |
| 2026-02 | $9,736 | 17 |
| 2026-03 | $15,959 | 19 |
| 2026-04 | $16,444 | 19 |
| 2026-05 | $22,755 | 17 |
| 2026-06 | $27,651 | 19 |
| 2026-07 | $63,840 | 20 |
| 2026-08 | $50,756 | 20 |
| 2026-09 | $61,685 | 20 |
| 2026-10 | $104,956 | 20 |
| 2026-11 | $139,062 | 21 |

## Nov 2025 vs Nov 2026 by group

| Group | Accounts | Nov 2025 | Nov 2026 |
|---|---|---|---|
| ITS (all) | ARL-ITS, cloudtamer, ITS-Sandbox, ARLPSU, LogArchive, KionTEST | $6,387 | $7,466 |
| Research projects | 13 small accounts in Nov 2026 (10 in Nov 2025, 2 of which have since closed) | $2,958 | $3,136 |
| GIDS | ARL-GIDS-Basecamp, GIDS-Nimbus | $0 | $128,462 |
| **Total** | | **$9,345** | **$139,064** |

The Nov 2025 ITS total of $6,387 matches the $6,399 "ITS Infrastructure" line on the invoice attached to IT-186851.

## ITS spend by role, Nov 2026

"Infrastructure" here means shared services that every project depends on. Everything else ITS runs, including the sandbox and test accounts, is other ITS production services.

| Role | Item | Nov 2026 |
|---|---|---|
| Infrastructure | Firewall pair `its-aws-usgw1-fw1` and `fw2` (EC2 compute only) | $363 |
| Infrastructure | Transit gateway (data processed $340, attachment hours $173) | $513 |
| Infrastructure | Site-to-site VPN | $47 |
| Infrastructure | cloudtamer (Kion) | $1,541 |
| Infrastructure | ARLPSU payer | $67 |
| Infrastructure | ARLPSU-LogArchive | $90 |
| **Infrastructure total** | | **$2,621** |
| Other ITS production | Rest of ARL-ITS (Exchange witness, Rancher, Splunk, partner, RDS, support plan, DNS, and so on) | $4,253 |
| Other ITS production | ARL-ITS-Sandbox (ITS needs it to do its work) | $546 |
| Other ITS production | ARL-ITS-KionTEST (ITS needs it to do its work) | $46 |
| **Other ITS production total** | | **$4,845** |
| **ITS total** | | **$7,466** |

ARL-ITS runs 14 instances: the 2 firewalls, 7 Rancher nodes, 2 Splunk, 2 small utility instances (partner and the Exchange witness), and 1 admin test instance.

### Why the transit gateway counts as infrastructure

One transit gateway (`tgw-09af6fe19682dc2ec`) has 16 attachments: 12 VPCs from other accounts, 3 ARL-ITS VPCs (mgmt, security, shared), and 1 VPN. ITS pays for it, and it exists to carry project traffic through the firewalls. The attachment hours cost scales with the number of attached VPCs. The data processing cost scales with project traffic. The ARL-ITS VPC line grew from $378 to $817 over the year. The Basecamp attachments are a likely cause, but that has not been verified.

## GIDS accounts, Nov 2026

Combined for ARL-GIDS-Basecamp and GIDS-Nimbus.

| Service | Cost |
|---|---|
| Claude Opus 5.5 (Bedrock) | $51,373 |
| EC2 compute | $37,036 |
| Claude Sonnet 5.5 (Bedrock) | $14,356 |
| Tax | $4,746 |
| EC2 other | $4,712 |

## Method

- Source: Cost Explorer in the payer account (`arlpsu-commercial` profile), `UnblendedCost`, monthly, grouped by linked account, region, service, and usage type.
- GovCloud usage appears in the commercial payer's Cost Explorer under the paired commercial account IDs. GovCloud itself has no Cost Explorer endpoint.
- Cost Explorer retains 14 months, so Oct 2025 and earlier were not available.
- Instance and transit gateway inventory came from the GovCloud ARL-ITS account (890884507059) using the `arl-its-govcloud` profile, read-only.
- The role classification (infrastructure vs other ITS production) is John's definition, not a tag or an AWS attribute.

## Caveats and open items

- The firewall cost is compute only. The firewalls' share of EBS, ENIs, data transfer, Firewall Manager, and DNS is inside the other ITS production line because Cost Explorer cannot attribute it. True infrastructure cost is somewhat higher than $2,621.
- Splunk ($525 per month, 2 instances) is classed as other ITS production. If it holds audit logs required for NIST 800-171, it belongs in infrastructure.
- Transit gateway data processing ($340) is driven by project traffic. Per-attachment byte counts (CloudWatch `BytesIn` and `BytesOut`) would show which accounts drive it. Not pulled.
- The Nov 2025 infrastructure split was not recomputed. Only the account-level group totals above are compared across years.
- The GIDS growth trend (about $128K in Nov 2026, rising each month since Jul 2026) is outside the scope of IT-186851 and is worth its own review.
