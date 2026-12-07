<#
.SYNOPSIS
    Lists the resources in an AWS account and sorts each one as Project, Compliance, or Platform.

.DESCRIPTION
    Read-only. Walks both GovCloud regions plus the global services (S3, IAM, Route 53) and returns one
    object per resource. Ownership comes from CloudFormation: every physical resource of every stack is
    mapped to its stack, so a resource inherits its stack's class.

    Class values:
      Project    Created for the project. Safe to delete during closure. A resource that belongs to a Project
                 stack has Owner set and is deleted with that stack.
      Compliance Owned by a central stack (any stack named ARL-*, cloudtamer-*, kion-*, or
                 cloudformation-service-role), or a log group with a central name (/arl/*, ARL-Base-*,
                 /aws/lambda/ARL-*, /aws/lambda/kion-*). Stays until the Archive OU move removes the stack.
                 Name matching is deliberately broad: anything that looks central is never deleted.
      Platform   Account plumbing that closure does not touch: default VPCs, ARL and Kion roles, SSO roles.

    Elevated is $true for items the ARL-Guardrails-Global SCP blocks for AdministratorAccess: log groups under
    /arl/, ARL-Base-, and /aws/lambda/ARL-Compliance-, and stacks that own a VPC flow log.

    A service call that fails (for example, an SCP denies it) is recorded in Warnings. An inventory with
    warnings is incomplete and must not be treated as empty.

    Requires Write-Log, Invoke-AwsCli, and Invoke-AwsJson to be loaded first.

.PARAMETER AwsProfile
    AWS CLI profile for the account. Always passed explicitly.

.PARAMETER Regions
    Regions to scan. Default is both GovCloud regions.

.PARAMETER RunId
    Run ID for log lines.

.EXAMPLE
    $inventory = Get-AccountInventory -AwsProfile mmso-oex-communications-govcloud -RunId 'a1b2c3d4'

.OUTPUTS
    PSCustomObject with Items (resources) and Warnings (strings).
#>
function Get-AccountInventory {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string]$AwsProfile,

        [string[]]$Regions = @('us-gov-west-1', 'us-gov-east-1'),

        [Parameter(Mandatory)]
        [string]$RunId
    )

    $complianceStackPattern = '^(ARL-|cloudtamer-|cloudformation-service-role$|kion-)'
    $centralLogGroupPattern = '^(/arl/|ARL-Base-|/aws/lambda/(ARL-|cloudtamer-|kion-))'
    $platformRolePattern = '^(CT-|cloudtamer-service-role$|OrganizationAccountAccessRole$|ARL-Splunk-|ARL-Default-|AWSReservedSSO_)'
    $protectedLogGroupPattern = '^(/arl/|ARL-Base-|/aws/lambda/ARL-Compliance-)'

    $items = [System.Collections.Generic.List[object]]::new()
    $warnings = [System.Collections.Generic.List[string]]::new()
    $ownerById = @{}

    $newItem = {
        param($Region, $Type, $Id, $Name, $Detail)
        [pscustomobject]@{
            Region   = $Region
            Type     = $Type
            Id       = $Id
            Name     = $Name
            Detail   = $Detail
            Owner    = ''
            Class    = 'Project'
            Elevated = $false
        }
    }
    $tagName = { param($Resource) ($Resource.Tags | Where-Object { $_.Key -eq 'Name' } | Select-Object -First 1).Value }

    $regionalLists = @(
        @{ Type = 'EC2 instance'; Command = @('ec2', 'describe-instances'); Select = {
                param($Json, $Region)
                foreach ($r in $Json.Reservations) { foreach ($i in $r.Instances) {
                        if ($i.State.Name -ne 'terminated') { & $newItem $Region 'EC2 instance' $i.InstanceId (& $tagName $i) "$($i.State.Name), $($i.InstanceType)" }
                    } }
            }
        }
        @{ Type = 'EBS volume'; Command = @('ec2', 'describe-volumes'); Select = {
                param($Json, $Region)
                foreach ($v in $Json.Volumes) { & $newItem $Region 'EBS volume' $v.VolumeId (& $tagName $v) "$($v.Size) GiB, $($v.State)" }
            }
        }
        @{ Type = 'EBS snapshot'; Command = @('ec2', 'describe-snapshots', '--owner-ids', 'self'); Select = {
                param($Json, $Region)
                foreach ($s in $Json.Snapshots) { & $newItem $Region 'EBS snapshot' $s.SnapshotId '' "$($s.VolumeSize) GiB" }
            }
        }
        @{ Type = 'AMI'; Command = @('ec2', 'describe-images', '--owners', 'self'); Select = {
                param($Json, $Region)
                foreach ($i in $Json.Images) { & $newItem $Region 'AMI' $i.ImageId $i.Name '' }
            }
        }
        @{ Type = 'Elastic IP'; Command = @('ec2', 'describe-addresses'); Select = {
                param($Json, $Region)
                foreach ($a in $Json.Addresses) { & $newItem $Region 'Elastic IP' $a.AllocationId '' $a.PublicIp }
            }
        }
        @{ Type = 'NAT gateway'; Command = @('ec2', 'describe-nat-gateways'); Select = {
                param($Json, $Region)
                foreach ($n in $Json.NatGateways) { if ($n.State -notin 'deleted', 'deleting') { & $newItem $Region 'NAT gateway' $n.NatGatewayId (& $tagName $n) $n.State } }
            }
        }
        @{ Type = 'VPC'; Command = @('ec2', 'describe-vpcs'); Select = {
                param($Json, $Region)
                foreach ($v in $Json.Vpcs) { & $newItem $Region 'VPC' $v.VpcId (& $tagName $v) ($v.CidrBlock + $(if ($v.IsDefault) { ' (default)' } else { '' })) }
            }
        }
        @{ Type = 'TGW attachment'; Command = @('ec2', 'describe-transit-gateway-vpc-attachments'); Select = {
                param($Json, $Region)
                foreach ($t in $Json.TransitGatewayVpcAttachments) { if ($t.State -notin 'deleted', 'deleting') { & $newItem $Region 'TGW attachment' $t.TransitGatewayAttachmentId '' "$($t.State), $($t.VpcId)" } }
            }
        }
        @{ Type = 'VPC endpoint'; Command = @('ec2', 'describe-vpc-endpoints'); Select = {
                param($Json, $Region)
                foreach ($e in $Json.VpcEndpoints) { if ($e.State -ne 'deleted') { & $newItem $Region 'VPC endpoint' $e.VpcEndpointId '' $e.ServiceName } }
            }
        }
        @{ Type = 'Security group'; Command = @('ec2', 'describe-security-groups'); Select = {
                param($Json, $Region)
                foreach ($g in $Json.SecurityGroups) { if ($g.GroupName -ne 'default') { & $newItem $Region 'Security group' $g.GroupId $g.GroupName $g.VpcId } }
            }
        }
        @{ Type = 'RDS instance'; Command = @('rds', 'describe-db-instances'); Select = {
                param($Json, $Region)
                foreach ($d in $Json.DBInstances) { & $newItem $Region 'RDS instance' $d.DBInstanceIdentifier '' $d.Engine }
            }
        }
        @{ Type = 'RDS cluster'; Command = @('rds', 'describe-db-clusters'); Select = {
                param($Json, $Region)
                foreach ($d in $Json.DBClusters) { & $newItem $Region 'RDS cluster' $d.DBClusterIdentifier '' $d.Engine }
            }
        }
        @{ Type = 'Lambda function'; Command = @('lambda', 'list-functions'); Select = {
                param($Json, $Region)
                foreach ($f in $Json.Functions) { & $newItem $Region 'Lambda function' $f.FunctionName '' $f.Runtime }
            }
        }
        @{ Type = 'Load balancer'; Command = @('elbv2', 'describe-load-balancers'); Select = {
                param($Json, $Region)
                foreach ($l in $Json.LoadBalancers) { & $newItem $Region 'Load balancer' $l.LoadBalancerArn $l.LoadBalancerName $l.Type }
            }
        }
        @{ Type = 'Log group'; Command = @('logs', 'describe-log-groups'); Select = {
                param($Json, $Region)
                foreach ($g in $Json.logGroups) { & $newItem $Region 'Log group' $g.logGroupName '' "$([math]::Round($g.storedBytes / 1KB)) KiB" }
            }
        }
        @{ Type = 'ECR repository'; Command = @('ecr', 'describe-repositories'); Select = {
                param($Json, $Region)
                foreach ($r in $Json.repositories) { & $newItem $Region 'ECR repository' $r.repositoryName '' '' }
            }
        }
        @{ Type = 'DynamoDB table'; Command = @('dynamodb', 'list-tables'); Select = {
                param($Json, $Region)
                foreach ($t in $Json.TableNames) { & $newItem $Region 'DynamoDB table' $t '' '' }
            }
        }
        @{ Type = 'SES identity'; Command = @('sesv2', 'list-email-identities'); Select = {
                param($Json, $Region)
                foreach ($i in $Json.EmailIdentities) { & $newItem $Region 'SES identity' $i.IdentityName '' $i.IdentityType }
            }
        }
        @{ Type = 'Secret'; Command = @('secretsmanager', 'list-secrets'); Select = {
                param($Json, $Region)
                foreach ($s in $Json.SecretList) { & $newItem $Region 'Secret' $s.Name '' '' }
            }
        }
        @{ Type = 'KMS alias'; Command = @('kms', 'list-aliases'); Select = {
                param($Json, $Region)
                foreach ($a in $Json.Aliases) { if ($a.AliasName -notlike 'alias/aws/*') { & $newItem $Region 'KMS alias' $a.AliasName '' $a.TargetKeyId } }
            }
        }
        @{ Type = 'SNS topic'; Command = @('sns', 'list-topics'); Select = {
                param($Json, $Region)
                foreach ($t in $Json.Topics) { & $newItem $Region 'SNS topic' $t.TopicArn '' '' }
            }
        }
        @{ Type = 'WorkSpace'; Command = @('workspaces', 'describe-workspaces'); Select = {
                param($Json, $Region)
                foreach ($w in $Json.Workspaces) { & $newItem $Region 'WorkSpace' $w.WorkspaceId $w.UserName $w.State }
            }
        }
        @{ Type = 'Backup vault'; Command = @('backup', 'list-backup-vaults'); Select = {
                param($Json, $Region)
                foreach ($v in $Json.BackupVaultList) { if ($v.BackupVaultName -ne 'Default') { & $newItem $Region 'Backup vault' $v.BackupVaultName '' "$($v.NumberOfRecoveryPoints) recovery points" } }
            }
        }
    )

    foreach ($region in $Regions) {
        Write-Log -Level DEBUG -RunId $RunId -Message "Scanning $region"

        try {
            $stackJson = Invoke-AwsJson -Arguments @('cloudformation', 'describe-stacks', '--profile', $AwsProfile, '--region', $region)
            foreach ($stack in $stackJson.Stacks) {
                $stackClass = if ($stack.StackName -match $complianceStackPattern) { 'Compliance' } else { 'Project' }
                $resources = (Invoke-AwsJson -Arguments @('cloudformation', 'list-stack-resources', '--stack-name', $stack.StackName, '--profile', $AwsProfile, '--region', $region)).StackResourceSummaries
                foreach ($resource in $resources) {
                    $ownerById[$resource.PhysicalResourceId] = @{ Stack = $stack.StackName; Class = $stackClass }
                }
                $stackItem = & $newItem $region 'CloudFormation stack' $stack.StackName '' $stack.StackStatus
                $stackItem.Class = $stackClass
                $stackItem.Elevated = [bool]($resources | Where-Object { $_.ResourceType -eq 'AWS::EC2::FlowLog' })
                $items.Add($stackItem)
            }
        }
        catch {
            $warnings.Add("$region CloudFormation stack list failed: $($_.Exception.Message)")
        }

        foreach ($list in $regionalLists) {
            try {
                $json = Invoke-AwsJson -Arguments (@() + $list.Command + @('--profile', $AwsProfile, '--region', $region))
                if ($null -eq $json) { continue }
                foreach ($item in (& $list.Select $json $region)) { $items.Add($item) }
            }
            catch {
                $warnings.Add("$region $($list.Type) list failed: $($_.Exception.Message)")
            }
        }
    }

    $globalRegion = $Regions[0]

    try {
        $bucketJson = Invoke-AwsJson -Arguments @('s3api', 'list-buckets', '--profile', $AwsProfile, '--region', $globalRegion)
        foreach ($bucket in $bucketJson.Buckets) {
            $location = (Invoke-AwsJson -Arguments @('s3api', 'get-bucket-location', '--bucket', $bucket.Name, '--profile', $AwsProfile, '--region', $globalRegion)).LocationConstraint
            $bucketRegion = if ($location) { $location } else { $globalRegion }
            $versions = Invoke-AwsJson -Arguments @('s3api', 'list-object-versions', '--bucket', $bucket.Name, '--max-items', '1', '--profile', $AwsProfile, '--region', $bucketRegion)
            $hasObjects = $versions -and ($versions.Versions -or $versions.DeleteMarkers)
            $items.Add((& $newItem $bucketRegion 'S3 bucket' $bucket.Name '' $(if ($hasObjects) { 'has objects' } else { 'empty' })))
        }
    }
    catch {
        $warnings.Add("S3 bucket list failed: $($_.Exception.Message)")
    }

    try {
        foreach ($user in (Invoke-AwsJson -Arguments @('iam', 'list-users', '--profile', $AwsProfile, '--region', $globalRegion)).Users) {
            $items.Add((& $newItem 'global' 'IAM user' $user.UserName '' ''))
        }
        foreach ($role in (Invoke-AwsJson -Arguments @('iam', 'list-roles', '--profile', $AwsProfile, '--region', $globalRegion)).Roles) {
            if ($role.Path -like '/aws-service-role/*') { continue }
            $roleItem = & $newItem 'global' 'IAM role' $role.RoleName '' ''
            if ($role.RoleName -match $platformRolePattern) { $roleItem.Class = 'Platform' }
            $items.Add($roleItem)
        }
    }
    catch {
        $warnings.Add("IAM list failed: $($_.Exception.Message)")
    }

    try {
        foreach ($zone in (Invoke-AwsJson -Arguments @('route53', 'list-hosted-zones', '--profile', $AwsProfile, '--region', $globalRegion)).HostedZones) {
            $items.Add((& $newItem 'global' 'Route 53 zone' $zone.Id $zone.Name ''))
        }
    }
    catch {
        $warnings.Add("Route 53 zone list failed: $($_.Exception.Message)")
    }

    foreach ($item in $items) {
        if ($item.Type -eq 'CloudFormation stack') { continue }

        $lookupId = $item.Id
        if ($item.Type -eq 'Log group' -and $item.Id -match '^/aws/lambda/(.+)$' -and $ownerById.ContainsKey($Matches[1])) {
            $lookupId = $Matches[1]
        }
        if ($ownerById.ContainsKey($lookupId)) {
            $item.Owner = $ownerById[$lookupId].Stack
            $item.Class = $ownerById[$lookupId].Class
        }
        if ($item.Type -eq 'VPC' -and $item.Detail -like '*(default)') { $item.Class = 'Platform' }
        if ($item.Type -eq 'Log group' -and $item.Id -cmatch $protectedLogGroupPattern) { $item.Elevated = $true }
        if ($item.Type -eq 'Log group' -and $item.Class -eq 'Project' -and $item.Id -match $centralLogGroupPattern) { $item.Class = 'Compliance' }
    }

    [pscustomobject]@{ Items = $items; Warnings = $warnings }
}
