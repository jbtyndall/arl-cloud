<#
.SYNOPSIS
    Sends a read-only (GET) request to the Kion API and returns the data.

.DESCRIPTION
    Reads the API key from the KION_API_KEY environment variable and sends it as a Bearer token. The key is
    never printed or logged. Only GET is allowed here on purpose. Writes need their own approved function.

    Kion wraps most responses as { "status": 200, "data": ... }. This returns the contents of data. A non-200
    status, or a body that is not JSON (the web UI HTML comes back with a 200 when the path lacks /api),
    throws a message that says what to check.

.PARAMETER Path
    Path under https://kion.arl.psu.edu/api, starting with a slash, for example /v3/project/44.

.PARAMETER BaseUrl
    Kion API base URL. Default https://kion.arl.psu.edu/api.

.EXAMPLE
    Invoke-KionApi -Path '/v3/project/44'

.OUTPUTS
    The data property of the response (PSCustomObject or array). $null when data is empty.

.NOTES
    See kion/docs/kion-api.md for the calls that work and the IDs that look alike.
#>
function Invoke-KionApi {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [ValidatePattern('^/')]
        [string]$Path,

        [string]$BaseUrl = 'https://kion.arl.psu.edu/api'
    )

    $apiKey = $env:KION_API_KEY
    if ([string]::IsNullOrWhiteSpace($apiKey)) {
        throw 'KION_API_KEY is not set. Set it in the environment of the shell that runs this script.'
    }

    try {
        $response = Invoke-RestMethod -Method Get -Uri ($BaseUrl + $Path) -Headers @{ Authorization = "Bearer $apiKey" } -ErrorAction Stop
    }
    catch {
        throw "Kion GET $Path failed: $($_.Exception.Message)"
    }

    if ($response -isnot [pscustomobject]) {
        throw "Kion GET $Path did not return JSON. Check that the base URL ends in /api."
    }
    if ($response.status -ne 200) {
        throw "Kion GET $Path returned status $($response.status)."
    }
    $response.data
}
