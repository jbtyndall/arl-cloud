<#
.SYNOPSIS
    Removes a closing account's access in Kion and moves its project to the Archive OU.

.DESCRIPTION
    Steps 3.3 and 3.4 of the account closure checklist
    (aws/docs/admin-guide/account-closure/aws-account-closure-checklist.md).

    Starts with the read-only report from Get-KionClosureState.ps1, then does these in order:
      1. Deletes each project cloud access role (Kion removes its IAM role from the account).
      2. Deletes SAML group associations for the project's own groups, if any exist.
      3. Deletes the project's own user groups. A group is deleted only when the report says "Safe to
         remove": no other project uses it and it is not a central admin group such as cloudtamer-Admins.
      4. Moves the project to the Archive OU with cloud_rule_setting remove ("Remove all inherited Cloud
         Rules") and financial_setting preserve ("Preserve financial history on the current OU").
         spend_plan_setting is keep and no project_funding is sent, so no spend plan is created.

    It does NOT delete the Kion account or project (that waits for the 90-day hold, Phase 4), does not create
    a spend plan, and does not touch Entra, Okta, or AD groups. Remove the Entra groups by hand. The report
    lists their names.

    Stops when the report is incomplete, when the project holds more than one account, or at the first
    failed call. Asks you to type the project name before any write.

    Undo: a deleted cloud access role is recreated with the settings logged at INFO before it is deleted.
    A deleted group needs recreating and re-adding the members. The move can be reversed by moving the
    project back, but Kion applies cloud rules again when it moves.

.PARAMETER AccountId
    12-digit AWS account number.

.PARAMETER ArchiveOuName
    Name of the Archive OU. Default Archive.

.PARAMETER ConfirmProjectName
    The exact project name, typed on the command line instead of at the prompt. The script stops if it does
    not match the project the account belongs to. Use it when the shell cannot answer prompts.

.EXAMPLE
    ./Close-KionProject.ps1 -AccountId 554608397257 -WhatIf

.EXAMPLE
    ./Close-KionProject.ps1 -AccountId 554608397257

.EXAMPLE
    ./Close-KionProject.ps1 -AccountId 554608397257 -ConfirmProjectName 'MMSO-OEX Communications' -Confirm:$false

.OUTPUTS
    None. Writes the report and log lines to the console. Every write is logged at INFO.

.NOTES
    Needs the KION_API_KEY environment variable. Run with -WhatIf first. The Kion calls are from the swagger
    spec on 2026-12-07. Only the cloud access role delete has been used on this instance before. See
    kion/docs/kion-api.md.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [string]$ArchiveOuName = 'Archive',

    [string]$ConfirmProjectName
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-KionApi.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-KionApiWrite.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)

$global:LASTEXITCODE = 0
$state = & (Join-Path $PSScriptRoot 'Get-KionClosureState.ps1') -AccountId $AccountId -ArchiveOuName $ArchiveOuName -PassThru
if ($LASTEXITCODE -ne 0 -or -not $state) {
    throw 'The Kion report is incomplete or failed, so the plan cannot be trusted. Nothing was changed.'
}

$project = $state.Project
$projectAccounts = @(Invoke-KionApi -Path "/v3/project/$($project.id)/accounts")
if ($projectAccounts.Count -ne 1) {
    throw "Project '$($project.name)' holds $($projectAccounts.Count) accounts. This script moves a whole project, so it only handles single-account projects. Create a new project under $ArchiveOuName and move the closing account by hand. Nothing was changed."
}
if ($project.ou_id -eq $state.ArchiveOuId) {
    throw "Project '$($project.name)' is already in the $ArchiveOuName OU. Nothing to do."
}

$removeGroups = @($state.Groups | Where-Object { $_.Verdict -eq 'Safe to remove' })
$keepGroups = @($state.Groups | Where-Object { $_.Verdict -ne 'Safe to remove' })

Write-Host ''
Write-Host "=== Plan for project '$($project.name)' (account $AccountId) ==="
$step = 1
foreach ($car in $state.Cars) {
    Write-Host "  $step. Delete cloud access role '$($car.Name)' (IAM role $($car.RoleName)). Kion removes the role from the account."
    $step++
}
foreach ($g in $removeGroups) {
    foreach ($row in $g.SamlRows) {
        Write-Host "  $step. Delete SAML association (ID $($row.id)) for group '$($g.Name)'."
        $step++
    }
    Write-Host "  $step. Delete Kion user group '$($g.Name)' ($($g.Members) members). Remove the same group in Entra by hand."
    $step++
}
Write-Host "  $step. Move project '$($project.name)' to the '$ArchiveOuName' OU. cloud_rule_setting=remove, financial_setting=preserve, spend_plan_setting=keep, no spend plan created."
foreach ($g in $keepGroups) { Write-Host "  Left alone: group '$($g.Name)' ($($g.Verdict))" }
Write-Host '  Not done here: deleting the Kion account or project (Phase 4, after the 90-day hold).'
Write-Host ''

if ($WhatIfPreference) {
    Write-Log -Level INFO -RunId $runId -Message "WhatIf: would run the plan above for project '$($project.name)'. Nothing was changed."
    return
}

if (-not $PSCmdlet.ShouldProcess("project $($project.name)", "Remove access and move to $ArchiveOuName")) { return }

$typed = if ($ConfirmProjectName) { $ConfirmProjectName } else { Read-Host "Type the project name to run the plan above ($($project.name))" }
if ($typed -ne $project.name) {
    throw 'The project name did not match. Nothing was changed.'
}

foreach ($car in $state.Cars) {
    $detail = Invoke-KionApi -Path "/v3/project-cloud-access-role/$($car.Id)"
    $policyNames = (@($detail.aws_iam_policies | ForEach-Object { $_.name }) | Where-Object { $_ }) -join ', '
    $grantedGroupNames = (@($state.Groups | Where-Object { $car.GroupIds -contains $_.Id } | ForEach-Object { $_.Name })) -join ', '
    Invoke-KionApiWrite -Method DELETE -Path "/v3/project-cloud-access-role/$($car.Id)" | Out-Null
    $before = "$($car.Name) (IAM role $($car.RoleName), groups $grantedGroupNames, policies $policyNames)"
    Write-Log -Level INFO -RunId $runId -Message "Deleted a Kion cloud access role. Project=$($project.name) Changes=Cloud access role: $before -> (none)"
}

foreach ($g in $removeGroups) {
    foreach ($row in $g.SamlRows) {
        Invoke-KionApiWrite -Method DELETE -Path "/v3/idms/group-association/$($row.id)" | Out-Null
        Write-Log -Level INFO -RunId $runId -Message "Deleted a Kion SAML association. Group=$($g.Name) Changes=SAML association: $($row.assertion_name) = $($row.assertion_regex) -> (none)"
    }
    Invoke-KionApiWrite -Method DELETE -Path "/v3/user-group/$($g.Id)" | Out-Null
    Write-Log -Level INFO -RunId $runId -Message "Deleted a Kion user group. Project=$($project.name) Changes=User group: $($g.Name) ($($g.Members) members, $($g.Idms)) -> (none)"
}

if ($removeGroups.Count -gt 0) {
    $removedIds = @($removeGroups | ForEach-Object { [int]$_.Id })
    $mappedAfter = @(Invoke-KionApi -Path "/v3/project/$($project.id)/permission-mapping") | ForEach-Object { $_.user_groups_ids } | Where-Object { $_ }
    $stillMapped = @($mappedAfter | Where-Object { $removedIds -contains [int]$_ })
    if ($stillMapped.Count -gt 0) {
        throw "A deleted group is still in the project's permission mapping. Fix it in the Kion UI, then run this script again to finish the move. Nothing after this point was run."
    }
}

$moveBody = @{
    destination_ou_id  = $state.ArchiveOuId
    cloud_rule_setting = 'remove'
    financial_setting  = 'preserve'
    spend_plan_setting = 'keep'
}
Invoke-KionApiWrite -Method POST -Path "/v3/project/$($project.id)/move" -Body $moveBody | Out-Null
Write-Log -Level INFO -RunId $runId -Message "Moved a Kion project. Project=$($project.name) Changes=OU: $($project.ou_id) -> $($state.ArchiveOuId) ($ArchiveOuName); cloud rules: remove; financial history: preserve; budgets: keep"

Write-Log -Level INFO -RunId $runId -Message "Finished. Remove these groups in Entra by hand: $(($removeGroups | ForEach-Object { $_.Name }) -join ', '). Then check the account in AWS for the compliance stacks Kion should have removed."
