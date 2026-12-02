<#
.SYNOPSIS
    Reports Azure management groups, role assignments, PIM eligibility, and the default management group, and flags problems.

.DESCRIPTION
    Read-only. Walks the management group tree under the tenant root, lists the role assignments
    at every management group and subscription, and checks each one against the directory.

    Flags:
      - DANGLING: an assignment whose principal no longer exists in Entra.
      - STANDING-USER: Owner or User Access Administrator held directly by a user. A role the user has
        activated through PIM is logged as ACTIVATED and is not flagged. Admin access should be
        eligible through an AZ- group. User Access Administrator at the root is expected during the build-out.
      - EXPIRING: a PIM eligible assignment that ends within WarnDays.
      - NO-DEFAULT-MG: the default management group is not set, so new subscriptions land at the tenant root.
      - OPEN-MG-CREATION: any user in the tenant can create management groups.
      - GROUP: an AZ- group that is missing, or Owner is not role-assignable.

    Run as a user who can read role assignments at the tenant root (a Reader at mg-arlpsu is not enough
    for the root-level checks).

.PARAMETER TenantId
    Entra tenant ID. Also the ID of the Tenant Root Group. Default is the ARL tenant.

.PARAMETER WarnDays
    Flag PIM eligible assignments that end within this many days. Default 60.

.PARAMETER ExpectedGroupNames
    AZ- groups that should exist. Default AZ-ARLPSU-Owner and AZ-ARLPSU-Reader.

.EXAMPLE
    ./Get-AzureRbacState.ps1

.EXAMPLE
    ./Get-AzureRbacState.ps1 -WarnDays 120

.OUTPUTS
    Writes log lines to the console. Returns the findings as objects. Exit code 1 if any finding exists, 0 if none.

.NOTES
    Needs a current sign-in to Azure Government: az cloud set --name AzureUSGovernment, then az login.
    Graph calls go to graph.microsoft.us and ARM calls to management.usgovcloudapi.net.
    Nothing is written to Azure. One call is a POST (Graph directoryObjects/getByIds), which only looks up
    objects by ID and changes nothing.
#>
[CmdletBinding()]
param(
    [ValidatePattern('^[0-9a-fA-F-]{36}$')]
    [string]$TenantId = 'a704ffbf-6752-4e15-9863-d25c5b90b2d1',

    [ValidateRange(1, 730)]
    [int]$WarnDays = 60,

    [string[]]$ExpectedGroupNames = @('AZ-ARLPSU-Owner', 'AZ-ARLPSU-Reader')
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot '..\common\Write-Log.ps1')

$arm = 'https://management.usgovcloudapi.net'
$graph = 'https://graph.microsoft.us/v1.0'
$ownerRoleId = '8e3af657-a8ff-443c-a75c-2fe8c4bcb635'
$userAccessAdminRoleId = '18d7d88d-d35e-4fb5-a5c3-7773c20a72d9'
$runId = [guid]::NewGuid().ToString('N').Substring(0, 8)
$findings = [System.Collections.Generic.List[object]]::new()
$script:tokens = @{}

<#
.SYNOPSIS
    Returns a bearer token for an Azure Government API from the current az sign-in.
.PARAMETER Resource
    The API audience, for example https://management.usgovcloudapi.net or https://graph.microsoft.us.
.OUTPUTS
    The access token string.
.NOTES
    Calls go through Invoke-RestMethod, not az rest. az is a .cmd file on Windows, so characters such as
    & and ( ) in a URL are read by cmd.exe and break the call.
#>
function Get-AccessToken {
    param([Parameter(Mandatory)][string]$Resource)

    $token = az account get-access-token --resource $Resource --query accessToken -o tsv
    if ($LASTEXITCODE -ne 0 -or -not $token) {
        throw "Could not get a token for $Resource. Run: az cloud set --name AzureUSGovernment, then az login"
    }
    return $token
}

<#
.SYNOPSIS
    Calls an Azure Government API and returns the parsed JSON.
.PARAMETER Url
    Full URL to call.
.PARAMETER Method
    GET or POST. Default GET. POST is used only for the Graph read-only lookup by ID.
.PARAMETER Body
    JSON body for a POST.
.PARAMETER AllowNotFound
    Returns $null on a 404 instead of throwing. Used for settings that may not exist.
.OUTPUTS
    The parsed response, or $null for a 404 when AllowNotFound is set.
.NOTES
    Stops with the API error text if the call fails.
#>
function Invoke-AzureApi {
    param(
        [Parameter(Mandatory)][string]$Url,
        [ValidateSet('GET', 'POST')][string]$Method = 'GET',
        [string]$Body,
        [switch]$AllowNotFound
    )

    $resource = if ($Url.StartsWith($graph)) { 'https://graph.microsoft.us' } else { $arm }
    if (-not $script:tokens.ContainsKey($resource)) {
        $script:tokens[$resource] = Get-AccessToken -Resource $resource
    }

    $parameters = @{
        Uri         = $Url
        Method      = $Method
        Headers     = @{ Authorization = "Bearer $($script:tokens[$resource])" }
        ContentType = 'application/json'
    }
    if ($Body) { $parameters.Body = $Body }

    try {
        return Invoke-RestMethod @parameters
    }
    catch {
        if ($AllowNotFound -and $_.Exception.Response.StatusCode -eq 404) { return $null }
        throw "API call failed for $Url. $($_.Exception.Message) $($_.ErrorDetails.Message)"
    }
}

<#
.SYNOPSIS
    Records a finding and logs it.
.PARAMETER Flag
    Short finding code.
.PARAMETER Detail
    What was found.
.OUTPUTS
    None.
#>
function Add-Finding {
    param([Parameter(Mandatory)][string]$Flag, [Parameter(Mandatory)][string]$Detail)

    $findings.Add([pscustomobject]@{ Flag = $Flag; Detail = $Detail })
    Write-Log -Level WARN -RunId $runId -Message "$Flag $Detail"
}

<#
.SYNOPSIS
    Returns every management group and subscription under a management group, with its scope path.
.PARAMETER Node
    A management group object returned with $expand=children and $recurse=true. The top node keeps its
    children under properties. Nested nodes keep them directly on the node.
.OUTPUTS
    Objects with Scope, Name, and Kind.
#>
function Get-ScopeList {
    param([Parameter(Mandatory)]$Node)

    $children = if ($Node.properties) { $Node.properties.children } else { $Node.children }
    foreach ($child in $children) {
        if ($child.type -like '*managementGroups') {
            [pscustomobject]@{ Scope = $child.id; Name = $child.name; Kind = 'ManagementGroup' }
            Get-ScopeList -Node $child
        }
        else {
            [pscustomobject]@{ Scope = "/subscriptions/$($child.name)"; Name = $child.displayName ?? $child.name; Kind = 'Subscription' }
        }
    }
}

Write-Log -Level INFO -RunId $runId -Message "Reading Azure RBAC state for tenant $TenantId. Read-only."

$tree = Invoke-AzureApi -Url "$arm/providers/Microsoft.Management/managementGroups/${TenantId}?api-version=2021-04-01&`$expand=children&`$recurse=true"
$scopes = @([pscustomobject]@{ Scope = "/providers/Microsoft.Management/managementGroups/$TenantId"; Name = 'Tenant Root Group'; Kind = 'ManagementGroup' }) + @(Get-ScopeList -Node $tree)
Write-Log -Level INFO -RunId $runId -Message ("Scopes found: {0} management groups (including the root), {1} subscriptions" -f @($scopes | Where-Object Kind -eq 'ManagementGroup').Count, @($scopes | Where-Object Kind -eq 'Subscription').Count)

$roleNames = @{}
$roleDefinitionPage = Invoke-AzureApi -Url "$arm/providers/Microsoft.Authorization/roleDefinitions?api-version=2022-04-01"
while ($roleDefinitionPage) {
    foreach ($definition in $roleDefinitionPage.value) {
        $roleNames[$definition.name] = $definition.properties.roleName
    }
    $roleDefinitionPage = if ($roleDefinitionPage.nextLink) { Invoke-AzureApi -Url $roleDefinitionPage.nextLink } else { $null }
}

$assignments = @{}
foreach ($scope in $scopes) {
    $result = Invoke-AzureApi -Url "$arm$($scope.Scope)/providers/Microsoft.Authorization/roleAssignments?api-version=2022-04-01&`$filter=atScope()"
    foreach ($assignment in $result.value) {
        $assignments[$assignment.id] = $assignment
    }
}
Write-Log -Level INFO -RunId $runId -Message "Distinct role assignments: $($assignments.Count)"

$principalIds = @($assignments.Values.properties.principalId | Sort-Object -Unique)
$lookupBody = @{ ids = $principalIds; types = @('user', 'group', 'servicePrincipal') } | ConvertTo-Json -Compress
$directory = @{}
foreach ($object in (Invoke-AzureApi -Url "$graph/directoryObjects/getByIds" -Method POST -Body $lookupBody).value) {
    $directory[$object.id] = $object
}

$activated = @{}
foreach ($scope in ($scopes | Where-Object Kind -eq 'ManagementGroup' | Where-Object Name -ne 'Tenant Root Group')) {
    $instances = Invoke-AzureApi -Url "$arm$($scope.Scope)/providers/Microsoft.Authorization/roleAssignmentScheduleInstances?api-version=2020-10-01&`$filter=atScope()"
    foreach ($instance in ($instances.value | Where-Object { $_.properties.assignmentType -eq 'Activated' })) {
        $key = "$($instance.properties.principalId)|$(($instance.properties.roleDefinitionId -split '/')[-1])|$($instance.properties.scope)"
        $activated[$key] = $instance.properties.endDateTime
    }
}

foreach ($assignment in ($assignments.Values | Sort-Object { $_.properties.scope })) {
    $principalId = $assignment.properties.principalId
    $roleId = ($assignment.properties.roleDefinitionId -split '/')[-1]
    $roleName = $roleNames[$roleId] ?? $roleId
    $scopePath = $assignment.properties.scope
    $object = $directory[$principalId]
    $who = if ($object) { $object.userPrincipalName ?? $object.displayName } else { 'NOT IN DIRECTORY' }

    Write-Log -Level INFO -RunId $runId -Message "ASSIGNMENT $roleName | $who ($principalId) | $scopePath"

    if (-not $object) {
        Add-Finding -Flag 'DANGLING' -Detail "$roleName at $scopePath for $principalId. The principal does not exist. Assignment $($assignment.name)"
    }
    elseif ($activated.ContainsKey("$principalId|$roleId|$scopePath")) {
        Write-Log -Level INFO -RunId $runId -Message "ACTIVATED $roleName at $scopePath held by $who through PIM until $($activated["$principalId|$roleId|$scopePath"])"
    }
    elseif ($assignment.properties.principalType -eq 'User' -and $roleId -in @($ownerRoleId, $userAccessAdminRoleId)) {
        Add-Finding -Flag 'STANDING-USER' -Detail "$roleName at $scopePath held directly by $who"
    }
}

foreach ($scope in ($scopes | Where-Object Kind -eq 'ManagementGroup' | Where-Object Name -ne 'Tenant Root Group')) {
    $eligible = Invoke-AzureApi -Url "$arm$($scope.Scope)/providers/Microsoft.Authorization/roleEligibilitySchedules?api-version=2020-10-01&`$filter=atScope()"
    foreach ($schedule in $eligible.value | Where-Object { $_.properties.scope -eq $scope.Scope }) {
        $principalId = $schedule.properties.principalId
        $roleName = $roleNames[($schedule.properties.roleDefinitionId -split '/')[-1]] ?? $schedule.properties.roleDefinitionId
        $end = $schedule.properties.endDateTime
        Write-Log -Level INFO -RunId $runId -Message "ELIGIBLE $roleName | $principalId ($($schedule.properties.principalType)) | $($scope.Name) | ends $end"
        if ($end -and ([datetime]$end) -lt (Get-Date).ToUniversalTime().AddDays($WarnDays)) {
            Add-Finding -Flag 'EXPIRING' -Detail "Eligible $roleName at $($scope.Name) for $principalId ends $end"
        }
    }
}

$defaultSetting = Invoke-AzureApi -Url "$arm/providers/Microsoft.Management/managementGroups/$TenantId/settings/default?api-version=2021-04-01" -AllowNotFound
if (-not $defaultSetting.properties.defaultManagementGroup) {
    Add-Finding -Flag 'NO-DEFAULT-MG' -Detail 'The default management group is not set. New subscriptions land at the tenant root.'
}
else {
    Write-Log -Level INFO -RunId $runId -Message "DEFAULT-MG $($defaultSetting.properties.defaultManagementGroup)"
}
if ($defaultSetting -and -not $defaultSetting.properties.requireAuthorizationForGroupCreation) {
    Add-Finding -Flag 'OPEN-MG-CREATION' -Detail 'Any user in the tenant can create management groups. Turn on "Require write permissions for creating new management groups".'
}

foreach ($name in $ExpectedGroupNames) {
    $group = (Invoke-AzureApi -Url "$graph/groups?`$filter=displayName eq '$name'&`$select=id,displayName,isAssignableToRole").value
    if (-not $group) {
        Add-Finding -Flag 'GROUP' -Detail "$name does not exist"
        continue
    }
    Write-Log -Level INFO -RunId $runId -Message "GROUP $name ($($group[0].id)) role-assignable=$($group[0].isAssignableToRole)"
    if ($name -like '*-Owner' -and -not $group[0].isAssignableToRole) {
        Add-Finding -Flag 'GROUP' -Detail "$name is not role-assignable. PIM cannot use it for Owner"
    }
}

Write-Log -Level INFO -RunId $runId -Message "Done. $($findings.Count) finding(s)."
$findings
if ($findings.Count -gt 0) { exit 1 }
