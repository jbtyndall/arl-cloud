<#
.SYNOPSIS
    Runs an AWS CLI call and returns the JSON output as objects.

.DESCRIPTION
    Adds `--output json` to the call, runs it through Invoke-AwsCli, and parses the result.
    Returns $null when the call succeeds but prints nothing, which some list calls do when the
    result is empty. A failed call throws, because an unreadable list must never look like an empty list.
    Requires Invoke-AwsCli to be loaded first.

.PARAMETER Arguments
    The arguments after `aws`, as an array. Pass --profile and --region explicitly.

.EXAMPLE
    Invoke-AwsJson -Arguments @('ec2', 'describe-vpcs', '--profile', 'arl-its-sandbox-govcloud', '--region', 'us-gov-west-1')

.OUTPUTS
    The parsed JSON (PSCustomObject), or $null for empty output.
#>
function Invoke-AwsJson {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments
    )

    $result = Invoke-AwsCli -Arguments ($Arguments + @('--output', 'json'))
    if ([string]::IsNullOrWhiteSpace($result.Output)) { return $null }
    $result.Output | ConvertFrom-Json
}
