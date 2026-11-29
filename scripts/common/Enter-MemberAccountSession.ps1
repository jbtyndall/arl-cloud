<#
.SYNOPSIS
    Signs in to a member account as OrganizationAccountAccessRole, from the management account.

.DESCRIPTION
    Assumes OrganizationAccountAccessRole in the member account using the management account SSO
    profile, then sets AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_SESSION_TOKEN in this
    PowerShell session so later `aws` calls act in the member account. The credentials last 15 minutes.

    This is the only way to create or change ARL-* roles. The ProtectRoles statement in the
    ARL-Guardrails-Global SCP blocks SSO administrators from doing it.

    Always call Exit-MemberAccountSession in a finally block with the object this function returns.

.PARAMETER AccountId
    The 12-digit member account ID.

.PARAMETER ManagementProfile
    AWS CLI profile for the management account (arlpsu-govcloud).

.PARAMETER SessionName
    Name for the role session. It shows up in CloudTrail as the session name.

.PARAMETER Region
    AWS region. Default us-gov-west-1.

.PARAMETER RoleName
    Role to assume. Default OrganizationAccountAccessRole.

.EXAMPLE
    $previous = Enter-MemberAccountSession -AccountId 882729674333 -ManagementProfile arlpsu-govcloud -SessionName ses-onboard-a1b2c3d4

.OUTPUTS
    Hashtable holding the previous credential environment variables, to pass to Exit-MemberAccountSession.

.NOTES
    Throws with the exact `aws sso login` command when the management profile token has expired.
#>
function Enter-MemberAccountSession {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [ValidatePattern('^\d{12}$')]
        [string]$AccountId,

        [Parameter(Mandatory)]
        [string]$ManagementProfile,

        [Parameter(Mandatory)]
        [string]$SessionName,

        [string]$Region = 'us-gov-west-1',

        [string]$RoleName = 'OrganizationAccountAccessRole'
    )

    $roleArn = "arn:aws-us-gov:iam::${AccountId}:role/$RoleName"
    $result = Invoke-AwsCli -AllowFailure -Arguments @(
        'sts', 'assume-role',
        '--profile', $ManagementProfile, '--region', $Region,
        '--role-arn', $roleArn, '--role-session-name', $SessionName,
        '--duration-seconds', '900', '--output', 'json')

    if ($result.ExitCode -ne 0) {
        if ($result.Output -match 'expired|Error loading SSO Token|Unable to locate credentials|token') {
            throw "The sign-in for profile '$ManagementProfile' is missing or expired. Run: aws sso login --profile $ManagementProfile"
        }
        throw "Could not assume $roleArn using profile '$ManagementProfile'. Check that the account ID is correct and that the role exists. AWS said: $($result.Output)"
    }

    $credentials = ($result.Output | ConvertFrom-Json).Credentials
    $previous = @{
        AWS_ACCESS_KEY_ID     = $env:AWS_ACCESS_KEY_ID
        AWS_SECRET_ACCESS_KEY = $env:AWS_SECRET_ACCESS_KEY
        AWS_SESSION_TOKEN     = $env:AWS_SESSION_TOKEN
    }
    $env:AWS_ACCESS_KEY_ID = $credentials.AccessKeyId
    $env:AWS_SECRET_ACCESS_KEY = $credentials.SecretAccessKey
    $env:AWS_SESSION_TOKEN = $credentials.SessionToken
    return $previous
}
