<#
.SYNOPSIS
    Read-only. Shows what Kion holds for an AWS account that is being closed.

.DESCRIPTION
    Step 0.2 and the planning half of steps 3.3 and 3.4 of the account closure checklist
    (aws/docs/admin-guide/account-closure/aws-account-closure-checklist.md).

    Finds the Kion account by its 12-digit number, then reports:
      - the Kion account, its project, the project's OU, and every other account in the project,
      - each project cloud access role (CAR) and the user groups it grants,
      - for each group: its identity system, member count, SAML associations, and whether any other
        project's CAR or permission mapping uses it,
      - the groups the project's permission mapping grants (these are listed, never removed by closure),
      - the Entra group names to remove in Entra by hand.

    A group is marked DO NOT TOUCH when another project uses it or its name starts with cloudtamer-. Only
    groups marked Safe to remove are candidates for deletion.

    Makes GET calls only. Needs the KION_API_KEY environment variable. Exits 1 when a lookup failed.

.PARAMETER AccountId
    12-digit AWS account number, for example 554608397257.

.PARAMETER EntraIdmsId
    Kion identity system ID for Entra ("ARL Single Sign-On"). Default 3.

.PARAMETER LegacyIdmsId
    Kion identity system ID for the legacy Okta system ("ARL WebAuth (Okta)"). Default 2.

.PARAMETER ArchiveOuName
    Name of the Archive OU. Default Archive.

.PARAMETER PassThru
    Also return the state object, for use in another script.

.EXAMPLE
    ./Get-KionClosureState.ps1 -AccountId 554608397257

.OUTPUTS
    None by default. With -PassThru, an object with Account, Project, Cars, Groups, and ArchiveOuId.

.NOTES
    Entra and Okta IDs are from kion/docs/kion-api.md and the live system on 2026-12-07. Verify them if
    the identity systems change.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^\d{12}$')]
    [string]$AccountId,

    [int]$EntraIdmsId = 3,

    [int]$LegacyIdmsId = 2,

    [string]$ArchiveOuName = 'Archive',

    [switch]$PassThru
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')
. (Join-Path $PSScriptRoot '..\common\Invoke-KionApi.ps1')

$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)
$failures = [System.Collections.Generic.List[string]]::new()

function Get-KionList {
    <#
    .SYNOPSIS
        Returns a Kion list as an array with no null entries.
    .DESCRIPTION
        Wrapping an empty result in @() gives a one-item array holding $null, which later calls treat as a real
        item. This drops nulls so an empty list stays empty.
    .PARAMETER Path
        Path under the Kion API base URL.
    .OUTPUTS
        Array of items. Empty array when Kion returns nothing.
    #>
    param([Parameter(Mandatory)][string]$Path)
    @(Invoke-KionApi -Path $Path) | Where-Object { $null -ne $_ }
}

$account = @(Get-KionList -Path '/v3/account') | Where-Object { $_.account_number -eq $AccountId } | Select-Object -First 1
if (-not $account) {
    throw "No Kion account has number $AccountId. Check the number, or look in /v3/account-cache for an account that is not attached to a project."
}

$project = Invoke-KionApi -Path "/v3/project/$($account.project_id)"
$ous = @(Get-KionList -Path '/v3/ou')
$projectOu = $ous | Where-Object { $_.id -eq $project.ou_id } | Select-Object -First 1
$archiveOu = @($ous | Where-Object { $_.name -eq $ArchiveOuName })
if ($archiveOu.Count -ne 1) {
    $failures.Add("Expected exactly one OU named '$ArchiveOuName', found $($archiveOu.Count).")
}
$idmsList = @(Get-KionList -Path '/v3/idms')
$idmsName = @{}
foreach ($idms in $idmsList) { $idmsName[[int]$idms.id] = $idms.name }

$projectAccounts = @(Get-KionList -Path "/v3/project/$($project.id)/accounts")

$cars = [System.Collections.Generic.List[object]]::new()
foreach ($summary in @(Get-KionList -Path "/v3/project/$($project.id)/project-cloud-access-role")) {
    $detail = Invoke-KionApi -Path "/v3/project-cloud-access-role/$($summary.id)"
    $cars.Add([pscustomobject]@{
            Id       = $summary.id
            Name     = $summary.name
            RoleName = $summary.aws_iam_role_name
            GroupIds = @($detail.user_groups | ForEach-Object { $_.id })
            UserIds  = @($detail.users | ForEach-Object { $_.id })
        })
}

$ownMappings = @(Get-KionList -Path "/v3/project/$($project.id)/permission-mapping")
$mappedGroupIds = @($ownMappings | ForEach-Object { $_.user_groups_ids } | Where-Object { $_ } | Sort-Object -Unique)

$groupIds = @($cars | ForEach-Object { $_.GroupIds } | Where-Object { $_ }) + $mappedGroupIds | Sort-Object -Unique

$otherUse = @{}
foreach ($groupId in $groupIds) { $otherUse[[int]$groupId] = [System.Collections.Generic.List[string]]::new() }

foreach ($other in @(Get-KionList -Path '/v3/project') | Where-Object { $_.id -ne $project.id }) {
    try {
        foreach ($summary in @(Get-KionList -Path "/v3/project/$($other.id)/project-cloud-access-role")) {
            $detail = Invoke-KionApi -Path "/v3/project-cloud-access-role/$($summary.id)"
            foreach ($g in @($detail.user_groups)) {
                if ($g -and $otherUse.ContainsKey([int]$g.id)) { $otherUse[[int]$g.id].Add("project $($other.id) $($other.name): CAR $($summary.name)") }
            }
        }
        foreach ($mapping in @(Get-KionList -Path "/v3/project/$($other.id)/permission-mapping")) {
            foreach ($g in @($mapping.user_groups_ids)) {
                if ($g -and $otherUse.ContainsKey([int]$g)) { $otherUse[[int]$g].Add("project $($other.id) $($other.name): permission mapping") }
            }
        }
    }
    catch {
        $failures.Add("Could not check project $($other.id) for shared groups: $($_.Exception.Message)")
    }
}

$associations = @{}
foreach ($idmsId in @($EntraIdmsId, $LegacyIdmsId)) {
    try { $associations[$idmsId] = @(Get-KionList -Path "/v3/idms/$idmsId/group-association") }
    catch { $failures.Add("Could not read SAML associations for identity system ${idmsId}: $($_.Exception.Message)"); $associations[$idmsId] = @() }
}

$groups = foreach ($groupId in $groupIds) {
    $detail = Invoke-KionApi -Path "/v3/user-group/$groupId"
    $group = $detail.user_group
    $samlRows = @(foreach ($idmsId in $associations.Keys) { $associations[$idmsId] | Where-Object { $_.user_group_id -eq $groupId } })
    $shared = @($otherUse[[int]$groupId])
    $reasons = @()
    $incomplete = $failures.Count -gt 0
    if ($group.name -like 'cloudtamer-*') { $reasons += 'central admin group name' }
    if ($shared.Count -gt 0) { $reasons += "used by $($shared.Count) other place(s)" }

    [pscustomobject]@{
        Id            = $groupId
        Name          = $group.name
        Idms          = "$($group.idms_id) $($idmsName[[int]$group.idms_id])"
        IdmsId        = [int]$group.idms_id
        Members       = @($detail.users).Count
        InCars        = @($cars | Where-Object { $_.GroupIds -contains $groupId } | ForEach-Object { $_.Id })
        InPermMapping = $mappedGroupIds -contains $groupId
        SamlRows      = $samlRows
        UsedElsewhere = $shared
        Verdict       = $(if ($incomplete) { 'UNKNOWN (report incomplete, see warnings)' } elseif ($reasons.Count -gt 0) { "DO NOT TOUCH ($($reasons -join '; '))" } else { 'Safe to remove' })
    }
}

Write-Host ''
Write-Host '=== Account and project ==='
Write-Host "Account:       $($account.account_name)  ($($account.account_number), Kion ID $($account.id))"
Write-Host "Project:       $($project.name)  (Kion ID $($project.id))"
Write-Host "Current OU:    $($projectOu.name)  (Kion ID $($project.ou_id))"
Write-Host "Move to OU:    $(if ($archiveOu.Count -eq 1) { "$($archiveOu[0].name)  (Kion ID $($archiveOu[0].id))" } else { 'NOT FOUND' })"
Write-Host "Archived:      $($project.archived)"
Write-Host "Description:   $($project.description)"
Write-Host "Accounts in project: $($projectAccounts.Count)"
foreach ($a in $projectAccounts) { Write-Host "  $($a.account_name)  ($($a.account_number))" }
if ($projectAccounts.Count -gt 1) {
    Write-Host 'More than one account is in this project. Moving the project would move them all. The closure doc says to create a new project under Archive and move only the closing account.'
}

Write-Host ''
Write-Host "=== Cloud access roles ($($cars.Count)) ==="
$groupNameById = @{}
foreach ($g in $groups) { $groupNameById[[int]$g.Id] = $g.Name }
foreach ($car in $cars) { Write-Host "  $($car.Name)  (IAM role $($car.RoleName), Kion ID $($car.Id))  grants: $(($car.GroupIds | ForEach-Object { $groupNameById[[int]$_] }) -join ', ')  direct users: $($car.UserIds.Count)" }

Write-Host ''
Write-Host "=== User groups ($(@($groups).Count)) ==="
foreach ($g in $groups) {
    Write-Host "  $($g.Name)  (Kion ID $($g.Id))"
    Write-Host "    Identity system: $($idmsName[[int]$g.IdmsId])   Members: $($g.Members)   Used by $($g.InCars.Count) cloud access role(s)   In permission mapping: $($g.InPermMapping)"
    Write-Host "    SAML associations: $(if ($g.SamlRows.Count -eq 0) { 'none in Kion' } else { ($g.SamlRows | ForEach-Object { "$($idmsName[[int]$_.idms_id]) (association ID $($_.id)): $($_.assertion_name) = $($_.assertion_regex)" }) -join '; ' })"
    foreach ($use in $g.UsedElsewhere) { Write-Host "    Also used by: $use" }
    Write-Host "    Verdict: $($g.Verdict)"
}

$entraGroups = @($groups | Where-Object { $_.IdmsId -eq $EntraIdmsId -and $_.Verdict -eq 'Safe to remove' })
Write-Host ''
Write-Host '=== Remove in Entra by hand ==='
if ($entraGroups.Count -eq 0) { Write-Host '  None.' }
foreach ($g in $entraGroups) { Write-Host "  $($g.Name)" }
Write-Host 'Kion has no SAML association for these groups unless shown above. Check the group exists in Entra under this exact name before you delete it.'

if ($failures.Count -gt 0) {
    Write-Host ''
    foreach ($f in $failures) { Write-Log -Level WARN -RunId $runId -Message $f }
    Write-Log -Level ERROR -RunId $runId -Message "Report is INCOMPLETE: $($failures.Count) lookup(s) failed. Do not treat any group as Safe to remove."
    exit 1
}

if ($PassThru) {
    [pscustomobject]@{ Account = $account; Project = $project; Cars = $cars; Groups = $groups; ArchiveOuId = $archiveOu[0].id }
}
