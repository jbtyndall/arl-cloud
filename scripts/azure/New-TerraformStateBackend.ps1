<#
.SYNOPSIS
Creates the locked-down storage account that holds the Azure Terraform state.

.DESCRIPTION
One-time, idempotent bootstrap for checklist item IAC-03. Registers the Microsoft.Storage resource provider if needed (a new subscription answers SubscriptionNotFound until it is registered), then creates a resource group, a storage account, and a blob container in arlpsu-cloudops, then locks them down:
 - Entra authentication only (shared key access off), HTTPS only, TLS 1.2 minimum, no anonymous blob access.
 - Blob versioning and 30-day soft delete for blobs and containers, so a corrupted or deleted state can be recovered.
 - Storage Blob Data Contributor on the container for the Owner group only.
 - CanNotDelete lock on the storage account.

The state holds the Kion client secret, so the data role is the only door in. Subscription Owner alone does not grant blob data access when shared keys are off.

Existing resources are left alone and reported. Re-running is safe. Every write is logged at INFO. Supports -WhatIf and -Confirm.

Sign in first: az cloud set --name AzureUSGovernment, then az login. The signed-in account needs Owner on the subscription (activate PIM first).

.PARAMETER SubscriptionId
Subscription that holds the backend. Defaults to arlpsu-cloudops.

.PARAMETER ResourceGroupName
Resource group for the storage account.

.PARAMETER StorageAccountName
Globally unique, 3 to 24 lowercase letters and numbers.

.PARAMETER ContainerName
Blob container that holds the state.

.PARAMETER Location
Azure region. ARL uses one region today.

.PARAMETER DataAccessGroupObjectId
Entra group that gets Storage Blob Data Contributor on the container. Defaults to AZ-ARLPSU-Owner.

.PARAMETER Tags
Optional resource tags as Key=Value strings, for example 'Owner=jbt8'.

.EXAMPLE
./New-TerraformStateBackend.ps1 -WhatIf

Shows what would be created without changing anything.

.EXAMPLE
./New-TerraformStateBackend.ps1 -Tags 'Owner=jbt8','Application=Terraform state'

Creates the backend and tags the resource group and storage account.

.OUTPUTS
None. Writes INFO lines for each change, and a summary of the values that go in backend.hcl.

.NOTES
Last updated: 2026-12-02. Does not create Terraform state or read any secret. The Terraform side is azure/terraform/backend.hcl.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'Medium')]
param(
    [string]$SubscriptionId = 'd7727469-363b-47ba-9cca-f2618b95a18e',
    [string]$ResourceGroupName = 'rg-arlpsu-tfstate-prod',
    [ValidatePattern('^[a-z0-9]{3,24}$')]
    [string]$StorageAccountName = 'starlpsutfstateprod',
    [string]$ContainerName = 'tfstate',
    [string]$Location = 'usgovvirginia',
    [string]$DataAccessGroupObjectId = '54514932-7a0c-4d37-9abc-57b7e40321ce',
    [string[]]$Tags = @()
)

$ErrorActionPreference = 'Stop'
$dataRole = 'Storage Blob Data Contributor'

<#
.SYNOPSIS
Writes a timestamped INFO line.
.PARAMETER Message
Text to log.
.EXAMPLE
Write-InfoLog 'Created resource group rg-x'
#>
function Write-InfoLog {
    param([Parameter(Mandatory)][string]$Message)
    Write-Host ("{0:u} INFO  {1}" -f (Get-Date), $Message)
}

<#
.SYNOPSIS
Runs an az command and throws with the command output if it fails.
.DESCRIPTION
Returns parsed JSON when the command prints JSON, otherwise the raw text.
.PARAMETER Arguments
Arguments after 'az'. Always include --subscription so the default subscription is never used.
.PARAMETER AllowFailure
Return $null instead of throwing, used for existence checks.
.EXAMPLE
Invoke-Az -Arguments 'group','exists','--name','rg-x','--subscription',$id
.OUTPUTS
Parsed JSON object, raw text, or $null.
#>
function Invoke-Az {
    param(
        [Parameter(Mandatory)][string[]]$Arguments,
        [switch]$AllowFailure
    )
    $output = & az @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) {
        if ($AllowFailure) { return $null }
        throw "az $($Arguments -join ' ') failed: $output"
    }
    $text = ($output | Out-String).Trim()
    if ($text.StartsWith('{') -or $text.StartsWith('[')) { return $text | ConvertFrom-Json }
    return $text
}

$cloud = Invoke-Az -Arguments 'cloud', 'show', '--query', 'name', '-o', 'tsv'
if ($cloud -ne 'AzureUSGovernment') {
    throw "az is set to '$cloud'. Run: az cloud set --name AzureUSGovernment, then az login."
}
$sub = Invoke-Az -Arguments 'account', 'show', '--subscription', $SubscriptionId, '--query', 'name', '-o', 'tsv' -AllowFailure
if (-not $sub) {
    throw "Subscription $SubscriptionId is not visible. Run: az login, and confirm the account has access to arlpsu-cloudops."
}
$accessProbe = Invoke-Az -Arguments 'group', 'list', '--subscription', $SubscriptionId, '--query', '[].name', '-o', 'tsv' -AllowFailure
if ($null -eq $accessProbe) {
    throw "Azure rejected access to $sub ($SubscriptionId). 'SubscriptionNotFound' here means the signed-in account has no role on it. Activate Owner in PIM (AZ-ARLPSU-Owner, Entra > Privileged Identity Management > My roles > Azure resources), wait a few minutes, run: az logout; az login, then retry."
}
Write-InfoLog "Using subscription $sub ($SubscriptionId), access confirmed"

$storageProviderRegistered = (Invoke-Az -Arguments 'provider', 'show', '--namespace', 'Microsoft.Storage', '--subscription', $SubscriptionId, '--query', 'registrationState', '-o', 'tsv') -eq 'Registered'
if ($storageProviderRegistered) {
    Write-InfoLog 'Microsoft.Storage is already registered'
}
elseif ($PSCmdlet.ShouldProcess($SubscriptionId, 'Register the Microsoft.Storage resource provider')) {
    Invoke-Az -Arguments 'provider', 'register', '--namespace', 'Microsoft.Storage', '--subscription', $SubscriptionId, '--wait' | Out-Null
    $storageProviderRegistered = $true
    Write-InfoLog "UPDATE subscription $SubscriptionId resource provider Microsoft.Storage: NotRegistered -> Registered"
}

$tagArgs = if ($Tags.Count -gt 0) { @('--tags') + $Tags } else { @() }

$rgExists = Invoke-Az -Arguments 'group', 'exists', '--name', $ResourceGroupName, '--subscription', $SubscriptionId
if ($rgExists -eq 'true') {
    Write-InfoLog "Resource group $ResourceGroupName already exists, left alone"
}
elseif ($PSCmdlet.ShouldProcess($ResourceGroupName, 'Create resource group')) {
    Invoke-Az -Arguments (@('group', 'create', '--name', $ResourceGroupName, '--location', $Location, '--subscription', $SubscriptionId) + $tagArgs) | Out-Null
    Write-InfoLog "CREATE resource group $ResourceGroupName in $Location"
}

$account = Invoke-Az -Arguments 'storage', 'account', 'show', '--name', $StorageAccountName, '--resource-group', $ResourceGroupName, '--subscription', $SubscriptionId -AllowFailure
if ($account) {
    Write-InfoLog "Storage account $StorageAccountName already exists, left alone"
}
else {
    if ($storageProviderRegistered) {
        $nameCheck = Invoke-Az -Arguments 'storage', 'account', 'check-name', '--name', $StorageAccountName, '--subscription', $SubscriptionId
        if (-not $nameCheck.nameAvailable) {
            throw "Storage account name $StorageAccountName is not available: $($nameCheck.message). Pick another with -StorageAccountName and update backend.hcl."
        }
    }
    else {
        Write-InfoLog "Name check for $StorageAccountName skipped because Microsoft.Storage is not registered yet (-WhatIf)"
    }
    if ($PSCmdlet.ShouldProcess($StorageAccountName, 'Create storage account')) {
        $createArgs = @(
            'storage', 'account', 'create', '--name', $StorageAccountName, '--resource-group', $ResourceGroupName,
            '--location', $Location, '--subscription', $SubscriptionId, '--kind', 'StorageV2', '--sku', 'Standard_GRS',
            '--allow-blob-public-access', 'false', '--allow-shared-key-access', 'false',
            '--min-tls-version', 'TLS1_2', '--https-only', 'true', '--default-action', 'Allow'
        ) + $tagArgs
        Invoke-Az -Arguments $createArgs | Out-Null
        Write-InfoLog "CREATE storage account $StorageAccountName (GRS, shared key off, TLS 1.2, no public blob access)"
    }
}

$blobService = if ($account -or $PSCmdlet.ShouldProcess($StorageAccountName, 'Read blob service settings')) {
    Invoke-Az -Arguments 'storage', 'account', 'blob-service-properties', 'show', '--account-name', $StorageAccountName, '--resource-group', $ResourceGroupName, '--subscription', $SubscriptionId -AllowFailure
}
$blobProtectionCurrent = $blobService -and $blobService.isVersioningEnabled -and
    $blobService.deleteRetentionPolicy.enabled -and $blobService.deleteRetentionPolicy.days -eq 30 -and
    $blobService.containerDeleteRetentionPolicy.enabled -and $blobService.containerDeleteRetentionPolicy.days -eq 30
if ($blobProtectionCurrent) {
    Write-InfoLog "Blob versioning and 30-day soft delete already set on $StorageAccountName, left alone"
}
elseif ($PSCmdlet.ShouldProcess($StorageAccountName, 'Enable blob versioning and 30-day soft delete')) {
    $oldVersioning = if ($blobService) { $blobService.isVersioningEnabled } else { 'unset' }
    $oldRetention = if ($blobService -and $blobService.deleteRetentionPolicy.enabled) { $blobService.deleteRetentionPolicy.days } else { 'off' }
    Invoke-Az -Arguments @(
        'storage', 'account', 'blob-service-properties', 'update', '--account-name', $StorageAccountName,
        '--resource-group', $ResourceGroupName, '--subscription', $SubscriptionId,
        '--enable-versioning', 'true', '--enable-delete-retention', 'true', '--delete-retention-days', '30',
        '--enable-container-delete-retention', 'true', '--container-delete-retention-days', '30'
    ) | Out-Null
    Write-InfoLog "UPDATE $StorageAccountName blob service: versioning $oldVersioning -> True, soft delete $oldRetention -> 30 days (blobs and containers)"
}

$container = Invoke-Az -Arguments 'storage', 'container-rm', 'show', '--storage-account', $StorageAccountName, '--resource-group', $ResourceGroupName, '--name', $ContainerName, '--subscription', $SubscriptionId -AllowFailure
if ($container) {
    Write-InfoLog "Container $ContainerName already exists, left alone"
}
elseif ($PSCmdlet.ShouldProcess($ContainerName, 'Create container')) {
    Invoke-Az -Arguments 'storage', 'container-rm', 'create', '--storage-account', $StorageAccountName, '--resource-group', $ResourceGroupName, '--name', $ContainerName, '--subscription', $SubscriptionId | Out-Null
    Write-InfoLog "CREATE container $ContainerName in $StorageAccountName"
}

$containerScope = "/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroupName/providers/Microsoft.Storage/storageAccounts/$StorageAccountName/blobServices/default/containers/$ContainerName"
$existingRole = Invoke-Az -Arguments 'role', 'assignment', 'list', '--assignee', $DataAccessGroupObjectId, '--role', $dataRole, '--scope', $containerScope, '--subscription', $SubscriptionId -AllowFailure
if ($existingRole -and @($existingRole).Count -gt 0) {
    Write-InfoLog "$dataRole already assigned to group $DataAccessGroupObjectId, left alone"
}
elseif ($PSCmdlet.ShouldProcess($containerScope, "Assign $dataRole to group $DataAccessGroupObjectId")) {
    Invoke-Az -Arguments 'role', 'assignment', 'create', '--assignee-object-id', $DataAccessGroupObjectId, '--assignee-principal-type', 'Group', '--role', $dataRole, '--scope', $containerScope, '--subscription', $SubscriptionId | Out-Null
    Write-InfoLog "CREATE role assignment $dataRole for group $DataAccessGroupObjectId on container $ContainerName"
}

$lockName = "lock-$StorageAccountName-cannotdelete"
$existingLock = Invoke-Az -Arguments 'lock', 'show', '--name', $lockName, '--resource-group', $ResourceGroupName, '--resource-name', $StorageAccountName, '--resource-type', 'Microsoft.Storage/storageAccounts', '--subscription', $SubscriptionId -AllowFailure
if ($existingLock) {
    Write-InfoLog "Lock $lockName already exists, left alone"
}
elseif ($PSCmdlet.ShouldProcess($StorageAccountName, 'Create CanNotDelete lock')) {
    Invoke-Az -Arguments 'lock', 'create', '--name', $lockName, '--lock-type', 'CanNotDelete', '--resource-group', $ResourceGroupName, '--resource-name', $StorageAccountName, '--resource-type', 'Microsoft.Storage/storageAccounts', '--subscription', $SubscriptionId | Out-Null
    Write-InfoLog "CREATE lock $lockName (CanNotDelete) on $StorageAccountName"
}

Write-InfoLog "Done. backend.hcl values: subscription_id=$SubscriptionId resource_group_name=$ResourceGroupName storage_account_name=$StorageAccountName container_name=$ContainerName"
