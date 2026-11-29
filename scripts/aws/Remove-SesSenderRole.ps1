<#
.SYNOPSIS
    Deletes an ARL-SES-Sender-* role from a member account.

.DESCRIPTION
    Offboards a sending account from Shared Email Sending. Deletes every inline policy on the role,
    then the role. Signs in through OrganizationAccountAccessRole from the management account because
    the ProtectRoles statement in ARL-Guardrails-Global blocks SSO administrators from deleting ARL-* roles.

    Only roles named ARL-SES-Sender-* can be removed with this script.

.PARAMETER AccountId
    12-digit ID of the member account.

.PARAMETER SenderName
    The role suffix. Example: Alerts removes ARL-SES-Sender-Alerts.

.PARAMETER ManagementProfile
    AWS CLI profile for the GovCloud management account. Default arlpsu-govcloud.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.EXAMPLE
    ./Remove-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts -WhatIf

.EXAMPLE
    ./Remove-SesSenderRole.ps1 -AccountId 882729674333 -SenderName Alerts

.OUTPUTS
    None. Writes log lines to the console. Every write is logged at INFO.

.NOTES
    Needs a current SSO sign-in: aws sso login --profile arlpsu-govcloud
    Does not remove recipient identities the team verified in its own SES.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9-]{1,40}$')]
    [string]$SenderName,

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
$previousCredentials = $null

try {
    if (-not $PSCmdlet.ShouldProcess("account $AccountId", "Delete role $roleName and its inline policies")) {
        Write-Log -Level INFO -RunId $runId -Message "WhatIf: would delete role $roleName and its inline policies in account $AccountId."
        return
    }

    $previousCredentials = Enter-MemberAccountSession -AccountId $AccountId -ManagementProfile $ManagementProfile -SessionName "ses-offboard-$runId" -Region $Region

    $existing = Invoke-AwsCli -AllowFailure -Arguments @('iam', 'get-role', '--role-name', $roleName, '--region', $Region, '--output', 'json')
    if ($existing.ExitCode -ne 0) {
        if ($existing.Output -match 'NoSuchEntity') {
            Write-Log -Level WARN -RunId $runId -Message "Role $roleName does not exist in account $AccountId. Nothing to do."
            return
        }
        throw "Could not read role ${roleName}: $($existing.Output)"
    }

    $policyNames = (Invoke-AwsCli -Arguments @('iam', 'list-role-policies', '--role-name', $roleName, '--region', $Region, '--query', 'PolicyNames', '--output', 'json')).Output | ConvertFrom-Json
    foreach ($policyName in $policyNames) {
        Invoke-AwsCli -Arguments @('iam', 'delete-role-policy', '--role-name', $roleName, '--policy-name', $policyName, '--region', $Region) | Out-Null
        Write-Log -Level INFO -RunId $runId -Message "Deleted an inline policy. Account=$AccountId Role=$roleName Changes=Policy: $policyName -> (none)"
    }

    $attached = (Invoke-AwsCli -Arguments @('iam', 'list-attached-role-policies', '--role-name', $roleName, '--region', $Region, '--query', 'AttachedPolicies[].PolicyArn', '--output', 'json')).Output | ConvertFrom-Json
    if ($attached.Count -gt 0) {
        throw "Role $roleName has managed policies attached ($($attached -join ', ')). Detach them by hand and run this again. This script only creates inline policies, so someone added these."
    }

    Invoke-AwsCli -Arguments @('iam', 'delete-role', '--role-name', $roleName, '--region', $Region) | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Deleted an IAM role. Account=$AccountId Changes=Role: $roleName -> (none)"
}
finally {
    if ($null -ne $previousCredentials) { Exit-MemberAccountSession -Previous $previousCredentials }
}
