<#
.SYNOPSIS
    Read-only inventory of an AWS account, sorted into project and compliance resources.

.DESCRIPTION
    Phase 0 of the account closure checklist (aws/docs/admin-guide/account-closure/aws-account-closure-checklist.md).
    Scans both GovCloud regions and the global services, then prints three lists:
      Project     Resources to delete during closure.
      Compliance  Resources owned by central stacks. They stay until the Archive OU move.
      Platform    Account plumbing that closure does not touch.

    Resources that belong to a Project stack show the stack in Owner and go away with it.
    Items marked Elevated need CT-GlobalAdmin or ARL-ITSCloudAdminRole to delete.

    Exits 1 when any service list failed. An inventory with failures is incomplete.

.PARAMETER AccountId
    12-digit ID of the account. The script stops if the profile signs in to a different account.

.PARAMETER AwsProfile
    AWS CLI profile for the account, for example mmso-oex-communications-govcloud.

.PARAMETER Regions
    Regions to scan. Default is us-gov-west-1 and us-gov-east-1.

.PARAMETER PassThru
    Also return the inventory objects, for use in another script.

.EXAMPLE
    ./Get-ProjectAwsInventory.ps1 -AccountId 554608397257 -AwsProfile mmso-oex-communications-govcloud

.OUTPUTS
    None by default. With -PassThru, the inventory items.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Makes no changes to the account.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [Parameter(Mandatory)]
    [string]$AwsProfile,

    [string[]]$Regions = @('us-gov-west-1', 'us-gov-east-1'),

    [switch]$PassThru
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsCli.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsJson.ps1')
. (Join-Path $PSScriptRoot '..\common\Get-AccountInventory.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)

$identity = Invoke-AwsCli -Arguments @('sts', 'get-caller-identity', '--profile', $AwsProfile, '--output', 'json') -AllowFailure
if ($identity.ExitCode -ne 0) {
    throw "Cannot sign in with profile $AwsProfile. Run: aws sso login --profile arlpsu-govcloud`n$($identity.Output)"
}
$signedInAccount = ($identity.Output | ConvertFrom-Json).Account
if ($signedInAccount -ne $AccountId) {
    throw "Profile $AwsProfile is account $signedInAccount, not $AccountId. Check the profile name."
}

Write-Log -Level INFO -RunId $runId -Message "Read-only inventory of account $AccountId, regions $($Regions -join ', ')"
$inventory = Get-AccountInventory -AwsProfile $AwsProfile -Regions $Regions -RunId $runId

$columns = 'Type', 'Id', 'Owner', 'Detail', 'Region', 'Elevated'
foreach ($class in 'Project', 'Compliance', 'Platform') {
    $group = @($inventory.Items | Where-Object { $_.Class -eq $class })
    Write-Host ''
    Write-Host "=== $class ($($group.Count)) ==="
    if ($group.Count -gt 0) {
        ($group | Sort-Object Region, Type, Id | Format-Table -Property $columns -AutoSize -Wrap | Out-String -Width 250).TrimEnd() | Write-Host
    }
}

$deleteWithStack = @($inventory.Items | Where-Object { $_.Class -eq 'Project' -and $_.Owner })
$deleteDirectly = @($inventory.Items | Where-Object { $_.Class -eq 'Project' -and -not $_.Owner })
Write-Host ''
Write-Log -Level INFO -RunId $runId -Message "Project resources: $($deleteDirectly.Count) to delete directly, $($deleteWithStack.Count) removed with their stack."

if ($inventory.Warnings.Count -gt 0) {
    foreach ($warning in $inventory.Warnings) { Write-Log -Level WARN -RunId $runId -Message $warning }
    Write-Log -Level ERROR -RunId $runId -Message "Inventory is INCOMPLETE: $($inventory.Warnings.Count) list call(s) failed. Fix the access problem and run again."
    if ($PassThru) { $inventory.Items }
    exit 1
}

if ($PassThru) { $inventory.Items }
