<#
.SYNOPSIS
    Runs the AWS CLI and returns its exit code and output.

.DESCRIPTION
    Wraps a native `aws` call so scripts can check the result the same way every time.
    By default a failed call throws an error that includes the CLI message. Use -AllowFailure
    when the caller handles the failure itself, for example to treat NoSuchEntity as "does not exist".

.PARAMETER Arguments
    The arguments after `aws`, as an array. Pass --profile, --region, and --output explicitly.

.PARAMETER AllowFailure
    Return the result instead of throwing when the CLI exits with a non-zero code.

.EXAMPLE
    Invoke-AwsCli -Arguments @('sts', 'get-caller-identity', '--profile', 'arlpsu-govcloud', '--output', 'json')

.OUTPUTS
    PSCustomObject with ExitCode (int) and Output (string, stdout and stderr combined).
#>
function Invoke-AwsCli {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments,

        [switch]$AllowFailure
    )

    $rawOutput = & aws @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $text = ($rawOutput | ForEach-Object { $_.ToString() }) -join [Environment]::NewLine

    if ($exitCode -ne 0 -and -not $AllowFailure) {
        throw "aws $($Arguments[0..1] -join ' ') failed (exit code $exitCode): $text"
    }

    [pscustomobject]@{ ExitCode = $exitCode; Output = $text }
}
