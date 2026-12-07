<#
.SYNOPSIS
    Deletes the project resources from an AWS account that is being closed.

.DESCRIPTION
    Phase 1 (and step 3.6) of the account closure checklist
    (aws/docs/admin-guide/account-closure/aws-account-closure-checklist.md).

    Runs Get-AccountInventory and deletes only the items classed Project that no stack owns. Items classed
    Compliance or Platform are never touched, and there is no switch that changes that. Items owned by a
    Project stack go away with the stack.

    Order: instances, load balancers, NAT gateways, VPC endpoints, AMIs, snapshots, volumes, Elastic IPs,
    security groups, stacks, log groups, then S3 buckets (emptied first, every version and delete marker).

    Project resources of a type the script does not handle (IAM, RDS, Lambda, KMS, secrets, and so on) are
    listed as MANUAL. The script deletes nothing when a Project resource is Elevated and no -ElevatedProfile
    is given. It stops at the first failure.

    Before deleting, the script prints the plan and asks the operator to type the account ID. An empty plan
    exits without asking.

.PARAMETER AccountId
    12-digit ID of the account. The script stops if a profile signs in to a different account.

.PARAMETER AwsProfile
    Standard SSO profile for the account.

.PARAMETER ElevatedProfile
    Profile with CT-GlobalAdmin Kion short-term keys for the account. Used only for items marked Elevated,
    which the ARL-Guardrails-Global SCP blocks for the standard role. Never reuse an SSO profile name.

.PARAMETER Regions
    Regions to scan. Default is us-gov-west-1 and us-gov-east-1.

.EXAMPLE
    ./Remove-ProjectAwsResources.ps1 -AccountId 554608397257 -AwsProfile mmso-oex-communications-govcloud -WhatIf

.EXAMPLE
    ./Remove-ProjectAwsResources.ps1 -AccountId 554608397257 -AwsProfile mmso-oex-communications-govcloud -ElevatedProfile oex-ctglobaladmin-govcloud

.OUTPUTS
    None. Writes log lines to the console. Every delete is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Run it yourself with the ! prefix in Claude Code or in a normal terminal. Run with -WhatIf first.
    Remove the Kion-key profile from ~/.aws/credentials when the closure is done.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [Parameter(Mandatory)]
    [string]$AwsProfile,

    [string]$ElevatedProfile,

    [string[]]$Regions = @('us-gov-west-1', 'us-gov-east-1')
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsCli.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsJson.ps1')
. (Join-Path $PSScriptRoot '..\common\Get-AccountInventory.ps1')
. (Join-Path $PSScriptRoot '..\common\Clear-S3BucketVersions.ps1')
. (Join-Path $PSScriptRoot '..\common\Remove-AccountResource.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)

$deleteOrder = 'EC2 instance', 'Load balancer', 'NAT gateway', 'VPC endpoint', 'AMI', 'EBS snapshot', 'EBS volume', 'Elastic IP', 'Security group', 'CloudFormation stack', 'Log group', 'S3 bucket'

foreach ($profileName in @($AwsProfile, $ElevatedProfile) | Where-Object { $_ }) {
    $identity = Invoke-AwsCli -Arguments @('sts', 'get-caller-identity', '--profile', $profileName, '--output', 'json') -AllowFailure
    if ($identity.ExitCode -ne 0) {
        throw "Cannot sign in with profile $profileName. For an SSO profile run: aws sso login --profile arlpsu-govcloud. For Kion keys, get fresh keys.`n$($identity.Output)"
    }
    $signedInAccount = ($identity.Output | ConvertFrom-Json).Account
    if ($signedInAccount -ne $AccountId) {
        throw "Profile $profileName is account $signedInAccount, not $AccountId. Nothing was changed."
    }
}

Write-Log -Level INFO -RunId $runId -Message "Scanning account $AccountId, regions $($Regions -join ', ')"
$inventory = Get-AccountInventory -AwsProfile $AwsProfile -Regions $Regions -RunId $runId

if ($inventory.Warnings.Count -gt 0) {
    foreach ($warning in $inventory.Warnings) { Write-Log -Level WARN -RunId $runId -Message $warning }
    throw "The inventory is incomplete ($($inventory.Warnings.Count) list call(s) failed), so the delete plan cannot be trusted. Nothing was changed."
}

$projectItems = @($inventory.Items | Where-Object { $_.Class -eq 'Project' -and -not $_.Owner })
$plan = @($projectItems | Where-Object { $_.Type -in $deleteOrder } | Sort-Object { $deleteOrder.IndexOf($_.Type) }, Region, Id)
$manual = @($projectItems | Where-Object { $_.Type -notin $deleteOrder })
$withStack = @($inventory.Items | Where-Object { $_.Class -eq 'Project' -and $_.Owner })

Write-Host ''
Write-Host "=== Delete plan: $($plan.Count) resource(s) ==="
if ($plan.Count -gt 0) {
    ($plan | Format-Table -Property Type, Id, Region, Elevated -AutoSize -Wrap | Out-String -Width 250).TrimEnd() | Write-Host
}
if ($withStack.Count -gt 0) {
    Write-Host ''
    Write-Host "$($withStack.Count) more resource(s) go away with their Project stack."
}
if ($manual.Count -gt 0) {
    Write-Host ''
    Write-Host "=== MANUAL: $($manual.Count) Project resource(s) this script does not delete ==="
    ($manual | Sort-Object Type, Id | Format-Table -Property Type, Id, Region -AutoSize -Wrap | Out-String -Width 250).TrimEnd() | Write-Host
}
Write-Host ''

if ($plan.Count -eq 0) {
    Write-Log -Level INFO -RunId $runId -Message "Nothing to delete in account $AccountId. Compliance and Platform resources are left alone by design."
    if ($manual.Count -gt 0) {
        Write-Log -Level WARN -RunId $runId -Message "$($manual.Count) Project resource(s) need manual cleanup (listed above)."
        exit 2
    }
    return
}

$needsElevation = @($plan | Where-Object { $_.Elevated })
if ($needsElevation.Count -gt 0 -and -not $ElevatedProfile) {
    throw "$($needsElevation.Count) item(s) in the plan are blocked by the guardrail SCP for the standard role. Get CT-GlobalAdmin Kion keys and pass -ElevatedProfile <profile>. Nothing was changed."
}

if ($WhatIfPreference) {
    Write-Log -Level INFO -RunId $runId -Message "WhatIf: would delete $($plan.Count) resource(s) from account $AccountId."
    return
}

if (-not $PSCmdlet.ShouldProcess("account $AccountId", "Delete $($plan.Count) project resource(s)")) { return }

$typed = Read-Host "Type the account ID ($AccountId) to delete the resources above"
if ($typed -ne $AccountId) {
    throw 'The account ID did not match. Nothing was changed.'
}

foreach ($item in $plan) {
    $useProfile = if ($item.Elevated) { $ElevatedProfile } else { $AwsProfile }
    Remove-AccountResource -Item $item -AwsProfile $useProfile -RunId $runId
}

Write-Log -Level INFO -RunId $runId -Message "Finished deleting $($plan.Count) resource(s) from account $AccountId. Run Get-ProjectAwsInventory.ps1 to confirm."
if ($manual.Count -gt 0) {
    Write-Log -Level WARN -RunId $runId -Message "$($manual.Count) Project resource(s) still need manual cleanup (listed above)."
    exit 2
}
