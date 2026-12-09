[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$envPath = Join-Path $projectRoot '.env'
if (Test-Path -LiteralPath $envPath) {
    throw '.env already exists. Existing local credentials were not changed.'
}
function New-LocalSecret {
    param([int]$ByteCount = 32)
    $secretBytes = New-Object byte[] $ByteCount
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($secretBytes) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($secretBytes)
}
$lines = @(
    'DB_NAME=event_platform'
    'DB_USERNAME=event_app'
    ('DB_PASSWORD=' + (New-LocalSecret))
    'DB_URL=jdbc:postgresql://localhost:5432/event_platform'
    ('JWT_SECRET_BASE64=' + (New-LocalSecret))
    'COOKIE_SECURE=false'
    'CACHE_ENABLED=false'
    'REDIS_HOST=localhost'
    'REDIS_PORT=6379'
    'APP_VERSION=local'
    'SEED_ENABLED=true'
    'ADMIN_LOGIN_ID=admin'
    ('ADMIN_PASSWORD=' + (New-LocalSecret -ByteCount 18))
    'SEED_USER_COUNT=10'
    ('SEED_USER_PASSWORD=' + (New-LocalSecret -ByteCount 18))
)
[IO.File]::WriteAllLines($envPath, $lines, (New-Object Text.UTF8Encoding($false)))
Write-Output 'Created ignored .env with random local-only credentials. Values are not printed.'
