[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$envPath = Join-Path $projectRoot '.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    throw 'Run scripts/dev/New-LocalEnv.ps1 first, then start PostgreSQL.'
}
$allowedKeys = @('DB_NAME','DB_USERNAME','DB_PASSWORD','DB_URL','JWT_SECRET_BASE64',
    'COOKIE_SECURE','CACHE_ENABLED','REDIS_HOST','REDIS_PORT','APP_VERSION',
    'SEED_ENABLED','ADMIN_LOGIN_ID','ADMIN_PASSWORD','SEED_USER_COUNT','SEED_USER_PASSWORD')
$previousValues = @{}
try {
    foreach ($line in [IO.File]::ReadAllLines($envPath)) {
        if ($line -match '^([A-Z][A-Z0-9_]*)=(.*)$' -and $allowedKeys -contains $Matches[1]) {
            $key = $Matches[1]
            $previousValues[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
            [Environment]::SetEnvironmentVariable($key, $Matches[2], 'Process')
        }
    }
    $wrapperPath = Join-Path $projectRoot 'app\backend\gradlew.bat'
    & $wrapperPath -p (Join-Path $projectRoot 'app\backend') bootRun --args='--spring.profiles.active=local'
    if ($LASTEXITCODE -ne 0) { throw 'Backend exited with an error.' }
} finally {
    foreach ($key in $previousValues.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previousValues[$key], 'Process')
    }
}
