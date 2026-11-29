<#
.SYNOPSIS
    Writes one log line in the standard ARL format.

.DESCRIPTION
    Format: [YYYY-MM-DD HH:MM:SS] [LEVEL] [run-id] message
    Time is UTC. The run ID ties together all lines from one script run.
    See docs/monitoring-standards.md, Section 4.

.PARAMETER Level
    INFO, WARN, ERROR, or DEBUG. Every write to a cloud environment is logged as INFO.

.PARAMETER Message
    The message. For a write, include what changed as old -> new.

.PARAMETER RunId
    Short value that identifies this script run.

.EXAMPLE
    Write-Log -Level INFO -RunId 'a1b2c3d4' -Message 'Created an IAM role. Changes=Role: (none) -> ARL-SES-Sender-Alerts'

.OUTPUTS
    None. Writes to the console (information stream).
#>
function Write-Log {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [ValidateSet('INFO', 'WARN', 'ERROR', 'DEBUG')]
        [string]$Level,

        [Parameter(Mandatory)]
        [string]$Message,

        [Parameter(Mandatory)]
        [string]$RunId
    )

    $timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm:ss')
    Write-Host ('[{0}] [{1}] [{2}] {3}' -f $timestamp, $Level, $RunId, $Message)
}
