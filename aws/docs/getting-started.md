# Getting Started

## Overview

ARL provides access to Amazon Web Services (AWS) through **AWS@ARL**, ARL's managed AWS environment supporting research, development, testing, and operational workloads that require cloud computing capabilities.

Access to AWS is managed through Kion and provisioned as dedicated AWS accounts for individual projects, organizations, and research groups. This approach provides separation of resources, billing, security controls, and administrative responsibilities between projects.

Most users will interact with AWS through the AWS Management Console after authenticating through Kion. Cloud resources are deployed within ARL-managed networking, security, and governance frameworks designed to support federally regulated and mission-focused research activities

## Understanding AWS@ARL

Before creating cloud resources, it is important to understand several core concepts used throughout ARL's AWS environment.

### AWS Accounts

Each project typically receives a dedicated [AWS account](https://docs.aws.amazon.com/accounts/latest/reference).

An AWS account serves as a security and administrative boundary that isolates one project from another. This separation provides benefits for:

- Security and access control
- Cost tracking and billing
- Resource management
- Compliance monitoring
- Operational independence

Unless otherwise approved, cloud resources should be deployed only within the AWS accounts assigned to your project or division.

### AWS GovCloud (US)

ARL utilizes [AWS GovCloud (US)](https://aws.amazon.com/govcloud-us) rather than standard commercial AWS Regions.

AWS GovCloud is a specialized AWS environment designed to support government agencies, contractors, and research organizations with regulatory, security, and [compliance](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-compliance.html) requirements. Workloads hosted in GovCloud benefit from enhanced controls and are operated by U.S. persons on U.S. soil.

Because [GovCloud differs from commercial AWS environments](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/using-services.html), some AWS services, features, and third-party integrations may not be available or may behave differently.

For more information, see the AWS GovCloud documentation: https://aws.amazon.com/govcloud-us

### Kion

[Kion](https://kion.io/) is ARL's cloud governance and account management platform.

Kion provides centralized management of AWS accounts, user access, budgets, and compliance controls. Users access AWS through Kion-assigned roles, ensuring that cloud resources are deployed and managed in accordance with ARL security, operational, and financial policies.

You'll use Kion to:

- View your projects and AWS accounts
- Launch the AWS Management Console
- Assume approved AWS roles
- View account information and budgets

For most users, Kion serves as the primary entry point into the AWS environment.

## Shared Responsibility
Successful use of AWS@ARL requires a shared responsibility model between ITS and project teams.

**ITS** is responsible for:

- AWS platform administration
- AWS account provisioning
- Network connectivity and integration
- Governance and compliance controls
- Identity and access management integration
- Cloud platform support services

**Project teams** are responsible for:

- Managing resources deployed within their AWS accounts
- Protecting data stored in cloud services
- Maintaining application security and configuration
- Managing costs and monitoring project budgets
- Complying with project-specific regulatory and security requirements
- Implementing backup and recovery processes not provided by managed services

**Project owners** are additionally responsible for:

- Providing accurate and current charge codes, funding sources, and budget information for AWS account billing and reporting
- Requesting the addition of users who require access to project resources
- Requesting the timely removal of users who no longer require access
- Periodically reviewing account access to ensure permissions remain appropriate
- Requesting updates to project ownership, funding information, or billing contacts when changes occur
- Requesting closure of AWS accounts when projects conclude

Users should ensure that cloud resources are properly secured, monitored, and maintained throughout their lifecycle.

## Next Steps

Depending on where you're at in the onboarding process:

- **New to AWS@ARL?** Review the AWS@ARL FAQ to learn more about ARL's AWS service offering.
- **New to AWS?** Explore the AWS Documentation and AWS Skill Builder for introductory training, tutorials, service overviews, and hands-on learning resources.
- **Need an AWS account?** See Request an AWS Account for account eligibility, funding requirements, and onboarding instructions.
- **Already have an AWS account?** Continue with the AWS User Guide to learn how to access AWS and being deploying resources.
- **Need assistance or want to discuss your workload?** Contact the ITS Service Desk and select the Cloud Architecture & Platforms service. Whether you're planning a new project or expanding an existing one, ITS can assist with AWS account requests, architecture reviews, networking requirements, security and compliance considerations, cost planning, and general AWS questions.