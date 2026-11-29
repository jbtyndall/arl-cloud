<#
.SYNOPSIS
    Creates an ARL-SES-Sender-* role in a member account so it can send through the shared ARL SES identity.

.DESCRIPTION
    Onboards a sending account to Shared Email Sending. In the member account it creates the role
    ARL-SES-Sender-<SenderName> with:
      - a trust policy that lets the account's own principals assume it, and
      - an inline policy that allows ses:SendEmail and ses:SendRawEmail, locked to one From address
        with the ses:FromAddress condition.

    The role must be created through OrganizationAccountAccessRole from the management account.
    The ProtectRoles statement in the ARL-Guardrails-Global SCP blocks SSO administrators from
    creating ARL-* roles. The script does that sign-in for you.

    Resource is "*" on purpose. SES also checks the recipient identity in the sending account, so a
    policy limited to the central identity ARN fails.

    The script refuses to run if the role already exists. Use Remove-SesSenderRole.ps1 first.

.PARAMETER AccountId
    12-digit ID of the member account that will send mail.

.PARAMETER SenderName
    Short name for the role suffix. Letters, numbers, and hyphens. Example: Alerts gives ARL-SES-Sender-Alerts.

.PARAMETER FromAddress
    The one From address this role may use. Must end in @aws.arl.psu.edu.

.PARAMETER ManagementProfile
    AWS CLI profile for the GovCloud management account. Default arlpsu-govcloud.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.EXAMPLE
    ./Add-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -FromAddress alerts@aws.arl.psu.edu -WhatIf

    Shows what would be created without changing anything.

.EXAMPLE
    ./Add-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -FromAddress alerts@aws.arl.psu.edu

    Creates ARL-SES-Sender-Alerts in account 882729674333.

.OUTPUTS
    None. Writes log lines to the console. Every write is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Does not verify recipients and does not request SES production access. The sending account
    is still in the SES sandbox until that is done.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9-]{1,40}$')]
    [string]$SenderName,

    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9._+-]+@aws\.arl\.psu\.edu$')]
    [string]$FromAddress,

    [string]$ManagementProfile = 'arlpsu-govcloud',

    [string]$Region = 'us-gov-west-1'
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-AwsCli.ps1')
. (Join-Path $PSScriptRoot '..\common\Enter-MemberAccountSession.ps1')
. (Join-Path $PSScriptRoot '..\common\Exit-MemberAccountSession.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)
$roleName = "ARL-SES-Sender-$SenderName"
$policyName = 'send-as-' + ($FromAddress -split '@')[0]
$trustPolicy = @{
    Version   = '2012-10-17'
    Statement = @(@{
            Effect    = 'Allow'
            Principal = @{ AWS = "arn:aws-us-gov:iam::${AccountId}:root" }
            Action    = 'sts:AssumeRole'
        })
} | ConvertTo-Json -Depth 6 -Compress
$sendPolicy = @{
    Version   = '2012-10-17'
    Statement = @(@{
            Effect    = 'Allow'
            Action    = @('ses:SendEmail', 'ses:SendRawEmail')
            Resource  = '*'
            Condition = @{ StringEquals = @{ 'ses:FromAddress' = $FromAddress } }
        })
} | ConvertTo-Json -Depth 6 -Compress

$tempFolder = Join-Path ([IO.Path]::GetTempPath()) "ses-onboard-$runId"
$previousCredentials = $null

try {
    if (-not $PSCmdlet.ShouldProcess("account $AccountId", "Create role $roleName locked to $FromAddress")) {
        Write-Log -Level INFO -RunId $runId -Message "WhatIf: would create role $roleName in account $AccountId with inline policy $policyName (From locked to $FromAddress)."
        return
    }

    $previousCredentials = Enter-MemberAccountSession -AccountId $AccountId -ManagementProfile $ManagementProfile -SessionName "ses-onboard-$runId" -Region $Region

    $existing = Invoke-AwsCli -AllowFailure -Arguments @('iam', 'get-role', '--role-name', $roleName, '--region', $Region, '--output', 'json')
    if ($existing.ExitCode -eq 0) {
        throw "Role $roleName already exists in account $AccountId. Run Remove-SesSenderRole.ps1 first if you want to recreate it."
    }
    if ($existing.Output -notmatch 'NoSuchEntity') {
        throw "Could not check whether $roleName exists: $($existing.Output)"
    }

    New-Item -ItemType Directory -Path $tempFolder | Out-Null
    $trustFile = Join-Path $tempFolder 'trust.json'
    $policyFile = Join-Path $tempFolder 'policy.json'
    Set-Content -Path $trustFile -Value $trustPolicy -Encoding ascii
    Set-Content -Path $policyFile -Value $sendPolicy -Encoding ascii

    Invoke-AwsCli -Arguments @('iam', 'create-role', '--role-name', $roleName, '--region', $Region,
        '--assume-role-policy-document', "file://$trustFile",
        '--description', 'Shared Email Sending: send through the central ARL SES identity', '--output', 'json') | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Created an IAM role. Account=$AccountId Changes=Role: (none) -> $roleName"

    Invoke-AwsCli -Arguments @('iam', 'put-role-policy', '--role-name', $roleName, '--region', $Region,
        '--policy-name', $policyName, '--policy-document', "file://$policyFile") | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Attached an inline policy. Account=$AccountId Role=$roleName Changes=Policy: (none) -> $policyName (ses:FromAddress=$FromAddress)"

    Write-Log -Level INFO -RunId $runId -Message "Done. Next: the sender must be out of the SES sandbox or send only to verified recipients in account $AccountId."
}
finally {
    if ($null -ne $previousCredentials) { Exit-MemberAccountSession -Previous $previousCredentials }
    if (Test-Path $tempFolder) { Remove-Item -Path $tempFolder -Recurse -Force }
}
