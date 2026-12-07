<#
.SYNOPSIS
    Deletes every object version and delete marker from an S3 bucket.

.DESCRIPTION
    Lists versions and delete markers, then deletes them in batches of at most 500 keys, and repeats until
    a full listing comes back empty. `delete-objects` accepts at most 1,000 keys per call. A listing page can
    hold only delete markers, so the loop stops only when both lists are empty, never on the first page
    with no versions. Does not delete the bucket.

    Requires Invoke-AwsCli, Invoke-AwsJson, and Write-Log to be loaded first.

.PARAMETER BucketName
    Bucket to empty.

.PARAMETER AwsProfile
    AWS CLI profile for the account.

.PARAMETER Region
    Region of the bucket.

.PARAMETER RunId
    Run ID for log lines.

.EXAMPLE
    Clear-S3BucketVersions -BucketName cf-templates-example -AwsProfile mmso-oex-communications-govcloud -Region us-gov-west-1 -RunId 'a1b2c3d4'

.OUTPUTS
    None. Logs the number of versions and delete markers removed at INFO.

.NOTES
    Batches go through a temporary JSON file because inline JSON hits "Argument list too long" on Windows.
#>
function Clear-S3BucketVersions {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string]$BucketName,

        [Parameter(Mandatory)]
        [string]$AwsProfile,

        [Parameter(Mandatory)]
        [string]$Region,

        [Parameter(Mandatory)]
        [string]$RunId
    )

    $batchSize = 500
    $removed = 0
    $batchFile = Join-Path ([System.IO.Path]::GetTempPath()) ("s3-delete-{0}.json" -f [guid]::NewGuid().ToString('N'))

    try {
        while ($true) {
            $listing = Invoke-AwsJson -Arguments @('s3api', 'list-object-versions', '--bucket', $BucketName, '--max-items', "$batchSize", '--profile', $AwsProfile, '--region', $Region)
            $objects = @()
            if ($listing) {
                $objects += @($listing.Versions | Where-Object { $_ } | ForEach-Object { @{ Key = $_.Key; VersionId = $_.VersionId } })
                $objects += @($listing.DeleteMarkers | Where-Object { $_ } | ForEach-Object { @{ Key = $_.Key; VersionId = $_.VersionId } })
            }
            if ($objects.Count -eq 0) { break }

            @{ Objects = $objects; Quiet = $true } | ConvertTo-Json -Depth 4 -Compress | Set-Content -Path $batchFile -Encoding ascii
            $batchPath = $batchFile -replace '\\', '/'
            $result = Invoke-AwsJson -Arguments @('s3api', 'delete-objects', '--bucket', $BucketName, '--delete', "file://$batchPath", '--profile', $AwsProfile, '--region', $Region)
            if ($result -and $result.Errors) {
                throw "delete-objects reported $(@($result.Errors).Count) error(s) on bucket $BucketName. First: $($result.Errors[0].Code) $($result.Errors[0].Message)"
            }
            $removed += $objects.Count
        }
    }
    finally {
        if (Test-Path $batchFile) { Remove-Item $batchFile -Force }
    }

    Write-Log -Level INFO -RunId $RunId -Message "Emptied an S3 bucket. Bucket=$BucketName Changes=Object versions and delete markers: $removed -> 0"
}
