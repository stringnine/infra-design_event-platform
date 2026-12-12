$ErrorActionPreference = 'Stop'
$version = '2.4.0'
$expectedHash = 'aaa90b3afc336faf90172c7addf45c4f41305f6f188e3d564f79466e80ac68e3'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$destination = Join-Path $repoRoot '.local/tools/k6'
New-Item -ItemType Directory -Force -Path $destination | Out-Null
$archive = Join-Path $destination "k6-v$version-windows-amd64.zip"
$download = "https://github.com/grafana/k6/releases/download/v$version/k6-v$version-windows-amd64.zip"
if (-not (Test-Path -LiteralPath $archive)) {
    Invoke-WebRequest -Uri $download -OutFile $archive
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) {
    throw 'k6 archive checksum mismatch; extraction refused'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($archive)
try {
    $entries = @($zip.Entries | Where-Object { $_.Name -eq 'k6.exe' })
    if ($entries.Count -ne 1) { throw 'Unexpected k6 archive contents' }
    $target = Join-Path $destination 'k6.exe'
    $source = $entries[0].Open()
    $hashAlgorithm = [System.Security.Cryptography.SHA256]::Create()
    try { $binaryHash = [BitConverter]::ToString($hashAlgorithm.ComputeHash($source)).Replace('-', '').ToLowerInvariant() }
    finally { $source.Dispose(); $hashAlgorithm.Dispose() }
    if (Test-Path -LiteralPath $target) {
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $binaryHash) {
            throw 'Existing k6 binary differs; automatic overwrite refused'
        }
    }
    else {
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $target, $false)
    }
}
finally { $zip.Dispose() }
& $target version
if ($LASTEXITCODE -ne 0) { throw 'k6 version check failed' }
Write-Output 'PASS: portable k6 2.4.0 prepared with verified SHA-256 under .local/tools/k6/.'
