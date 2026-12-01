# Request an AWS Account

## Overview

AWS accounts are provisioned within **AWS GovCloud (US)** for approved research, development, testing, and operational workloads. Each AWS account must be associated with an active funding source and designated project owner(s).

**AWS GovCloud (US) is ARL's standard and supported AWS environment.** Accounts are provisioned in GovCloud, even for unclassified workloads that do not process, store, or transmit Controlled Unclassified Information (CUI), due to ARL security, compliance, and governance requirements.

Accounts are typically assigned to projects or research groups rather than individual users. Multiple authorized users can be granted access to the same AWS account.

## Before You Submit a Request

Before requesting an AWS account, be prepared to provide:

- Project name and description
- Principal Investigator or Project Owner
- Funding or charge code information
- Estimated project duration

Please review the Getting Started Guide and AWS@ARL FAQ.

## Account Request Process

1. Submit a request to the ITS Service Desk
   - https://help.arl.psu.edu
   - help@arl.psu.edu
2. Include the information listed in the Required Information for AWS Account Requests section.
3. ITS will review the request, validate the funding information, and coordinate any additional requirements with project personnel.
4. Once approved, ITS will provision the AWS account, configure governance controls, and grant access to approved users.

## Required Information for AWS Account Requests

Please provide the following information with your request.

> All fields are required unless otherwise noted.
>
> **Note:** All AWS accounts will be provisioned within AWS GovCloud (US), regardless of workload classification, including unclassified workloads that do not process, store, or transmit Controlled Unclassified Information (CUI), in accordance with ARL security, compliance, and governance requirements.

| Field | Description |
| ----- | ----------- |
| **Project Name** | The name of the project. If the AWS account is not associated with a sponsored project, provide the applicable department, division, office, or team name.<br><br>*Example (project):* Project DeLorean<br>*Example (division):* Temporal Research Division |
| **Project Description** | A brief, declassified description of the project and its intended use of AWS sufficient to support account provisioning and review. If known, please include the types of workloads to be deployed and the AWS services expected to be used.<br><br>*Example:*<br><br>Research initiative focused on achieving reliable temporal displacement using a modified DeLorean.<br><br>AWS resources will support ingestion and analysis of time-travel telemetry (Kinesis, S3), plutonium consumption and fuel-efficiency trends (Athena, QuickSight), flux capacitor monitoring and alerting (CloudWatch, SNS), and 1.21 GW power-generation experiments (EC2). Historical timeline data, including sports results and almanac records, may be archived for future reference, historical research, and paradox prevention (Rekognition, Glacier). |
| **Special Security, Compliance, or Sponsor Requirements** | Describe any data sensitivity, regulatory, contractual, export-control, privacy, cybersecurity, or sponsor-imposed requirements associated with this project that may affect account configuration, security controls, or compliance obligations. Examples include CUI, ITAR, EAR, PHI, PII, FERPA, sponsor-specific requirements, or institutional security requirements. If no special requirements apply, enter "N/A".<br><br>*Example:* Project data contains Controlled Unclassified Timeline Information (CUTI). Access to future-event data, sports almanacs, and alternate timeline records must be restricted to authorized project personnel. |
| **Owning Division / OBS** | The office, division, and/or OBS Code responsible for the AWS account. (See OBS Code Org Chart)<br><br>*Example:* Temporal Research Division (00088) |
| **Charge Code** | The charge code used to fund AWS usage. This may be an awarded project, contract, grant, or department/division/office overhead.<br><br>*Example:* 195511122204 |
| **Budgeted Amount** | The approved not-to-exceed budget for AWS usage during the funding period. The ITS Asset Manager will establish a requisition in this amount for AWS charges.<br><br>*Example:* $1,210,000,000 |
| **Funding Period** | The period during which AWS charges may be incurred. For sponsored projects, this typically aligns with the project period of performance. For overhead accounts, funding periods must fall within the current University Fiscal Year (UFY).<br><br>*Example:* October 26, 1985 -- November 5, 1955 |
| **PI/Funding Point(s) of Contact** | Individual(s) responsible for funding, budgeting, and financial oversight of the AWS account. AWS access is not granted based solely on designation as a PI/FPOC.<br><br>PIs/FPOCs requiring AWS access must also be designated as a Technical Point of Contact or Additional Initial User.<br><br>*Example:* Emmett L. Brown (elb1885) |
| **Technical Point(s) of Contact** | The individual(s) responsible for administration of the AWS account and cloud resources. TPOCs will be granted administrative access to the AWS account and are responsible for approving requests to add or remove users.<br><br>If a PI/FPOC requires AWS access, they must also be designated as a TPOC or listed under Additional Users.<br><br>*Example:*<br>Emmett L. Brown (elb1885)<br>Marty McFly (msm85) |
| **Additional Initial Users** *(optional)* | Other individuals who require access to the AWS Management Console. By default, users will be granted administrative access unless otherwise specified. If reduced permissions are required, please include the requested access level or describe the user's responsibilities.<br><br>Leave blank if no additional users require access at account creation. Additional users may be added later by submitting a new request to the ITS Service Desk. The initial account request should only include only those users who require immediate access to the AWS account.<br><br>*Example:*<br>Clara Clayton Brown (ccb1885)<br>George McFly (gdm55) - Read-only access for timeline documentation and historical record-keeping<br>Biff Tannen (bht2015) - Read-only access; access to the Historical Sports Statistics Archive is expressly prohibited |

## What Happens Next?

After receiving your request, ITS will:

- Review the submitted information for completeness.
- Validate project ownership, funding, and billing information.
- Consult with project personnel regarding any specialized security, networking, compliance, or technical requirements, as needed.
- Provision an AWS account within AWS GovCloud (US) in accordance with ARL cloud governance, security, and compliance requirements.
- Integrate the account with Kion and configure applicable ARL governance controls.
- Grant access to approved users and Technical Points of Contact.
- Provide instructions for accessing AWS through Kion and the AWS Management Console.

Once your AWS account has been provisioned, continue with the AWS User Guide to learn how to access and begin using AWS resources.

***Note:** Account provisioning timelines may vary based on project requirements, funding approvals, and temporal anomalies. Changes to project scope, funding, ownership, or local pine tree populations may affect account provisioning activities.*