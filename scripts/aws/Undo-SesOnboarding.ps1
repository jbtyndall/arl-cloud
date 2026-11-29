<#
.SYNOPSIS
    Backs out Shared Email Sending for a sending account.

.DESCRIPTION
    Removes everything the onboarding scripts added, in one run:
      1. each ARL-SES-Sender-* role listed in -SenderName (Remove-SesSenderRole.ps1),
      2. each recipient identity listed in -RecipientAddress (Remove-SesRecipient.ps1),
      3. the SCP attachment, only if -DetachScp is given.

    Asks for confirmation once. Nothing in the central ARL-ITS identity is touched. Missing items
    are skipped with a WARN, so it is safe to run again after a partial failure.

.PARAMETER AccountId
    12-digit ID of the sending account.

.PARAMETER SenderName
    Role suffixes to remove. Alerts removes ARL-SES-Sender-Alerts.

.PARAMETER RecipientAddress
    Recipient identities to delete from the account's SES.

.PARAMETER DetachScp
    Also detach the ARL-Deny-SES-Send-Except-Approved SCP from this account.

.PARAMETER ScpPolicyId
    SCP policy ID. Default p-iyjam8nn (ARL-Deny-SES-Send-Except-Approved).

.PARAMETER ManagementProfile
    AWS CLI profile for the GovCloud management account. Default arlpsu-govcloud.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.EXAMPLE
    ./Undo-SesOnboarding.ps1 -AccountId 882729674333 -SenderName Alerts -RecipientAddress jbt8@arl.psu.edu -DetachScp -WhatIf

.EXAMPLE
    ./Undo-SesOnboarding.ps1 -AccountId 882729674333 -SenderName Alerts -RecipientAddress jbt8@arl.psu.edu

.OUTPUTS
    None. Writes log lines to the console. Every write is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Detach the SCP only when no sender role is left in the account, or its workloads lose SES.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [ValidatePattern('^[A-Za-z0-9-]{1,40}$')]
    [string[]]$SenderName = @(),

    [string[]]$RecipientAddress = @(),

    [switch]$DetachScp,

    [string]$ScpPolicyId = 'p-iyjam8nn',

    [string]$ManagementProfile = 'arlpsu-govcloud',

    [string]$Region = 'us-gov-west-1'
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsCli.ps1')

if ($SenderName.Count -eq 0 -and $RecipientAddress.Count -eq 0 -and -not $DetachScp) {
    throw 'Nothing to undo. Give at least one of -SenderName, -RecipientAddress, or -DetachScp.'
}

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)
$summary = "roles: $($SenderName -join ', '); recipients: $($RecipientAddress -join ', '); detach SCP: $($DetachScp.IsPresent)"
$previewOnly = $WhatIfPreference
$proceed = $PSCmdlet.ShouldProcess("account $AccountId", "Back out Shared Email Sending ($summary)")

if (-not $proceed -and -not $previewOnly) { return }

$childCommon = @{ AccountId = $AccountId; ManagementProfile = $ManagementProfile; Region = $Region; Confirm = $false }
if ($previewOnly) { $childCommon['WhatIf'] = $true }
$scriptFolder = $PSScriptRoot

foreach ($name in $SenderName) {
    & (Join-Path $scriptFolder 'Remove-SesSenderRole.ps1') @childCommon -SenderName $name
}
foreach ($address in $RecipientAddress) {
    & (Join-Path $scriptFolder 'Remove-SesRecipient.ps1') @childCommon -RecipientAddress $address
}

if ($DetachScp) {
    if ($previewOnly) {
        Write-Log -Level INFO -RunId $runId -Message "WhatIf: would detach SCP $ScpPolicyId from account $AccountId."
        return
    }
    $targets = (Invoke-AwsCli -Arguments @('organizations', 'list-policies-for-target', '--target-id', $AccountId, '--filter', 'SERVICE_CONTROL_POLICY', '--profile', $ManagementProfile, '--region', $Region, '--query', 'Policies[].Id', '--output', 'json')).Output | ConvertFrom-Json
    if ($targets -notcontains $ScpPolicyId) {
        Write-Log -Level WARN -RunId $runId -Message "SCP $ScpPolicyId is not attached to account $AccountId. Nothing to do."
    }
    else {
        Invoke-AwsCli -Arguments @('organizations', 'detach-policy', '--policy-id', $ScpPolicyId, '--target-id', $AccountId, '--profile', $ManagementProfile, '--region', $Region) | Out-Null
        Write-Log -Level INFO -RunId $runId -Message "Detached a Service Control Policy. PolicyId=$ScpPolicyId Target=$AccountId Changes=SCP attachment: $ScpPolicyId -> (none)"
    }
}
