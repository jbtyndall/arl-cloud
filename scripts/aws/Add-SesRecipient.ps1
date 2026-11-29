<#
.SYNOPSIS
    Creates a verified-recipient email identity in a sending account's SES (sandbox use).

.DESCRIPTION
    While an account is in the SES sandbox, it can only send to addresses verified in that account.
    This creates the email identity in the sending account. SES emails the recipient a link. The
    identity stays PENDING until they click it.

    Signs in through OrganizationAccountAccessRole from the management account, so no profile for
    the sending account is needed. Refuses domain identities and anything not shaped like an email address.

.PARAMETER AccountId
    12-digit ID of the sending account.

.PARAMETER RecipientAddress
    The email address to verify.

.PARAMETER ManagementProfile
    AWS CLI profile for the GovCloud management account. Default arlpsu-govcloud.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.EXAMPLE
    ./Add-SesRecipient.ps1 -AccountId 882729674333 -RecipientAddress jbt8@arl.psu.edu -WhatIf

.EXAMPLE
    ./Add-SesRecipient.ps1 -AccountId 882729674333 -RecipientAddress jbt8@arl.psu.edu

.OUTPUTS
    None. Writes log lines to the console. Every write is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'Medium')]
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
    if (-not $PSCmdlet.ShouldProcess("account $AccountId", "Create SES email identity $RecipientAddress")) {
        Write-Log -Level INFO -RunId $runId -Message "WhatIf: would create SES email identity $RecipientAddress in account $AccountId."
        return
    }

    $previousCredentials = Enter-MemberAccountSession -AccountId $AccountId -ManagementProfile $ManagementProfile -SessionName "ses-recipient-add-$runId" -Region $Region

    $existing = Invoke-AwsCli -AllowFailure -Arguments @('sesv2', 'get-email-identity', '--email-identity', $RecipientAddress, '--region', $Region, '--output', 'json')
    if ($existing.ExitCode -eq 0) {
        Write-Log -Level WARN -RunId $runId -Message "Identity $RecipientAddress already exists in account $AccountId. Nothing to do."
        return
    }
    if ($existing.Output -notmatch 'NotFoundException') {
        throw "Could not check whether $RecipientAddress exists: $($existing.Output)"
    }

    Invoke-AwsCli -Arguments @('sesv2', 'create-email-identity', '--email-identity', $RecipientAddress, '--region', $Region, '--output', 'json') | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Created an SES email identity. Account=$AccountId Region=$Region Changes=Identity: (none) -> $RecipientAddress (PENDING until the recipient clicks the emailed link)"
}
finally {
    if ($null -ne $previousCredentials) { Exit-MemberAccountSession -Previous $previousCredentials }
}
