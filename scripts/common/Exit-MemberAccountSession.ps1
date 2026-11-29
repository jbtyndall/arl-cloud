<#
.SYNOPSIS
    Restores the credential environment variables saved by Enter-MemberAccountSession.

.DESCRIPTION
    Puts AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_SESSION_TOKEN back to what they were
    before the member account session started. Variables that were not set are removed.

.PARAMETER Previous
    The hashtable returned by Enter-MemberAccountSession.

.EXAMPLE
    Exit-MemberAccountSession -Previous $previous

.OUTPUTS
    None.
#>
function Exit-MemberAccountSession {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [hashtable]$Previous
    )

    foreach ($name in $Previous.Keys) {
        if ([string]::IsNullOrEmpty($Previous[$name])) {
            Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
        }
        else {
            Set-Item -Path "Env:$name" -Value $Previous[$name]
        }
    }
}
