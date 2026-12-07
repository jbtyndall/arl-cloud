<#
.SYNOPSIS
    Deletes one resource from an inventory item.

.DESCRIPTION
    Takes one item from Get-AccountInventory and deletes it with the right CLI call for its type. Logs every
    delete at INFO as old -> new. A resource that is already gone is logged at WARN and skipped, so a rerun
    after a partial failure is safe. Any other failure throws with the CLI message.

    Handled types: EC2 instance, Load balancer, NAT gateway, VPC endpoint, AMI, EBS snapshot, EBS volume,
    Elastic IP, Security group, CloudFormation stack, Log group, and S3 bucket. Other types throw, because
    the caller must route them to manual cleanup.

    Requires Write-Log, Invoke-AwsCli, Invoke-AwsJson, and Clear-S3BucketVersions to be loaded first.

.PARAMETER Item
    One inventory item (Type, Id, Region).

.PARAMETER AwsProfile
    AWS CLI profile to delete with. Pass the elevated profile for items marked Elevated.

.PARAMETER RunId
    Run ID for log lines.

.EXAMPLE
    Remove-AccountResource -Item $item -AwsProfile mmso-oex-communications-govcloud -RunId 'a1b2c3d4'

.OUTPUTS
    None.

.NOTES
    Waits for instances and stacks to finish deleting, because later steps depend on them.
#>
function Remove-AccountResource {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [pscustomobject]$Item,

        [Parameter(Mandatory)]
        [string]$AwsProfile,

        [Parameter(Mandatory)]
        [string]$RunId
    )

    $region = $Item.Region
    $id = $Item.Id
    $common = @('--profile', $AwsProfile, '--region', $region)
    $goneMessage = 'NotFound|does not exist|InvalidVolume|InvalidSnapshot|InvalidAMIID|LoadBalancerNotFound|ResourceNotFoundException|NoSuchBucket|InvalidGroup|InvalidAllocationID|InvalidVpcEndpointId|NatGatewayNotFound'

    $delete = {
        param([string[]]$CliArguments)
        $result = Invoke-AwsCli -Arguments ($CliArguments + $common) -AllowFailure
        if ($result.ExitCode -ne 0) {
            if ($result.Output -match $goneMessage) {
                Write-Log -Level WARN -RunId $RunId -Message "$($Item.Type) $id in $region is already gone. Skipped."
                return $false
            }
            throw "Deleting $($Item.Type) $id in $region failed: $($result.Output)"
        }
        $true
    }

    $deleted = $false
    switch ($Item.Type) {
        'EC2 instance' {
            $deleted = & $delete @('ec2', 'terminate-instances', '--instance-ids', $id, '--output', 'json')
            if ($deleted) { Invoke-AwsCli -Arguments (@('ec2', 'wait', 'instance-terminated', '--instance-ids', $id) + $common) | Out-Null }
        }
        'Load balancer' { $deleted = & $delete @('elbv2', 'delete-load-balancer', '--load-balancer-arn', $id) }
        'NAT gateway' {
            $deleted = & $delete @('ec2', 'delete-nat-gateway', '--nat-gateway-id', $id, '--output', 'json')
            if ($deleted) {
                $deadline = (Get-Date).AddMinutes(10)
                do {
                    Start-Sleep -Seconds 10
                    $state = (Invoke-AwsJson -Arguments (@('ec2', 'describe-nat-gateways', '--nat-gateway-ids', $id) + $common)).NatGateways[0].State
                } while ($state -ne 'deleted' -and (Get-Date) -lt $deadline)
                if ($state -ne 'deleted') { throw "NAT gateway $id is still $state after 10 minutes." }
            }
        }
        'VPC endpoint' { $deleted = & $delete @('ec2', 'delete-vpc-endpoints', '--vpc-endpoint-ids', $id, '--output', 'json') }
        'AMI' { $deleted = & $delete @('ec2', 'deregister-image', '--image-id', $id) }
        'EBS snapshot' { $deleted = & $delete @('ec2', 'delete-snapshot', '--snapshot-id', $id) }
        'EBS volume' { $deleted = & $delete @('ec2', 'delete-volume', '--volume-id', $id) }
        'Elastic IP' { $deleted = & $delete @('ec2', 'release-address', '--allocation-id', $id) }
        'Security group' { $deleted = & $delete @('ec2', 'delete-security-group', '--group-id', $id, '--output', 'json') }
        'CloudFormation stack' {
            $deleted = & $delete @('cloudformation', 'delete-stack', '--stack-name', $id)
            if ($deleted) { Invoke-AwsCli -Arguments (@('cloudformation', 'wait', 'stack-delete-complete', '--stack-name', $id) + $common) | Out-Null }
        }
        'Log group' { $deleted = & $delete @('logs', 'delete-log-group', '--log-group-name', $id) }
        'S3 bucket' {
            Clear-S3BucketVersions -BucketName $id -AwsProfile $AwsProfile -Region $region -RunId $RunId
            $deleted = & $delete @('s3api', 'delete-bucket', '--bucket', $id)
        }
        default { throw "Remove-AccountResource does not handle type '$($Item.Type)'. Delete $id by hand." }
    }

    if ($deleted) {
        Write-Log -Level INFO -RunId $RunId -Message "Deleted a resource. Type=$($Item.Type) Region=$region Changes=$($Item.Type): $id -> (none)"
    }
}
