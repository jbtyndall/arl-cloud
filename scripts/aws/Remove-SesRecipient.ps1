<#
.SYNOPSIS
    Deletes a recipient email identity from a sending account's SES.

.DESCRIPTION
    Removes an email-address identity (verified or pending) from the sending account. Refuses
    domain identities, so it cannot touch aws.arl.psu.edu. Signs in through
    OrganizationAccountAccessRole from the management account.

.PARAMETER AccountId
    12-digit ID of the sending account.

.PARAMETER RecipientAddress
    The email address identity to delete.

.PARAMETER ManagementProfile
    AWS CLI profile for the GovCloud management account. Default arlpsu-govcloud.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.EXAMPLE
    ./Remove-SesRecipient.ps1 -AccountId 882729674333 -RecipientAddress jbt8@arl.psu.edu -WhatIf

.EXAMPLE
    ./Remove-SesRecipient.ps1 -AccountId 882729674333 -RecipientAddress jbt8@arl.psu.edu

.OUTPUTS
    None. Writes log lines to the console. Every write is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Deleting a verified identity means the recipient must verify again to get mail from this account.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')]
    [string]$RecipientAddress,

    [string]$ManagementProfile = 'arlpsu-govcloud',

    [string]$Region = 'us-gov-west-1'
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsCli.ps1')
. (Join-Path $PSScriptRoot '..\common\Enter-MemberAccountSession.ps1')
. (Join-Path $PSScriptRoot '..\common\Exit-MemberAccountSession.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)
$previousCredentials = $null

try {
    if (-not $PSCmdlet.ShouldProcess("account $AccountId", "Delete SES email identity $RecipientAddress")) {
        Write-Log -Level INFO -RunId $runId -Message "WhatIf: would delete SES email identity $RecipientAddress in account $AccountId."
        return
    }

    $previousCredentials = Enter-MemberAccountSession -AccountId $AccountId -ManagementProfile $ManagementProfile -SessionName "ses-recipient-remove-$runId" -Region $Region

    $existing = Invoke-AwsCli -AllowFailure -Arguments @('sesv2', 'get-email-identity', '--email-identity', $RecipientAddress, '--region', $Region, '--output', 'json')
    if ($existing.ExitCode -ne 0) {
        if ($existing.Output -match 'NotFoundException') {
            Write-Log -Level WARN -RunId $runId -Message "Identity $RecipientAddress does not exist in account $AccountId. Nothing to do."
            return
        }
        throw "Could not read identity ${RecipientAddress}: $($existing.Output)"
    }

    $identity = $existing.Output | ConvertFrom-Json
    if ($identity.IdentityType -ne 'EMAIL_ADDRESS') {
        throw "$RecipientAddress is a $($identity.IdentityType) identity, not an email address. Refusing to delete it."
    }
    $oldStatus = if ($identity.VerifiedForSendingStatus) { 'verified' } else { 'pending' }

    Invoke-AwsCli -Arguments @('sesv2', 'delete-email-identity', '--email-identity', $RecipientAddress, '--region', $Region) | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Deleted an SES email identity. Account=$AccountId Region=$Region Changes=Identity: $RecipientAddress ($oldStatus) -> (none)"
}
finally {
    if ($null -ne $previousCredentials) { Exit-MemberAccountSession -Previous $previousCredentials }
}
