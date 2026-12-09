<#
.SYNOPSIS
    Sends a write request (POST or DELETE) to the Kion API.

.DESCRIPTION
    The only function in the scripts that changes Kion. Invoke-KionApi stays GET-only on purpose. Callers
    must log the change at INFO themselves, with old -> new, because only the caller knows what it means.

    Reads the key from the KION_API_KEY environment variable and never prints it. Kion answers deletes with
    either an empty body or { "status": 200 }. Success is status 200 or 201 (the project move returns 201). Anything else throws with the status and message.

.PARAMETER Method
    POST or DELETE.

.PARAMETER Path
    Path under https://kion.arl.psu.edu/api, starting with a slash.

.PARAMETER Body
    Optional hashtable sent as JSON.

.PARAMETER BaseUrl
    Kion API base URL. Default https://kion.arl.psu.edu/api.

.EXAMPLE
    Invoke-KionApiWrite -Method DELETE -Path '/v3/project-cloud-access-role/50'

.OUTPUTS
    The data property of the response, or $null when Kion returns no body.

.NOTES
    Say what a write does and how to undo it before calling this. See kion/docs/kion-api.md.
#>
function Invoke-KionApiWrite {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [ValidateSet('POST', 'DELETE')]
        [string]$Method,

        [Parameter(Mandatory)]
        [ValidatePattern('^/')]
        [string]$Path,

        [hashtable]$Body,

        [string]$BaseUrl = 'https://kion.arl.psu.edu/api'
    )

    $apiKey = $env:KION_API_KEY
    if ([string]::IsNullOrWhiteSpace($apiKey)) {
        throw 'KION_API_KEY is not set. Set it in the environment of the shell that runs this script.'
    }

    $request = @{
        Method      = $Method
        Uri         = $BaseUrl + $Path
        Headers     = @{ Authorization = "Bearer $apiKey" }
        ErrorAction = 'Stop'
    }
    if ($Body) {
        $request['Body'] = $Body | ConvertTo-Json -Depth 6
        $request['ContentType'] = 'application/json'
    }

    try {
        $response = Invoke-RestMethod @request
    }
    catch {
        $detail = $_.ErrorDetails.Message
        throw "Kion $Method $Path failed: $($_.Exception.Message) $detail"
    }

    if ($null -eq $response -or $response -eq '') { return $null }
    if ($response -isnot [pscustomobject]) {
        throw "Kion $Method $Path did not return JSON. Check that the base URL ends in /api."
    }
    if ($response.status -notin 200, 201) {
        throw "Kion $Method $Path returned status $($response.status)."
    }
    $response.data
}
