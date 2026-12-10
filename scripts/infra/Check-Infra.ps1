param(
    [string]$PythonPath = 'python',
    [string]$TerraformPath = 'terraform',
    [string]$ShellCheckPath = 'shellcheck'
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$oldTfData = $env:TF_DATA_DIR
$oldUtf8 = $env:PYTHONUTF8
$oldMapping = $env:BC_SKIP_MAPPING
Push-Location $repoRoot
try {
    $env:PYTHONUTF8 = '1'
    $env:BC_SKIP_MAPPING = 'true'
    & $TerraformPath '-chdir=infra/terraform' fmt -check -recursive
    if ($LASTEXITCODE -ne 0) { throw 'Terraform formatting failed' }
    foreach ($stack in @('bootstrap', 'environments/lab')) {
        $stackId = $stack.Replace('/', '-')
        $env:TF_DATA_DIR = Join-Path $repoRoot ".local/terraform-static/$stackId"
        New-Item -ItemType Directory -Force $env:TF_DATA_DIR | Out-Null
        & $TerraformPath "-chdir=infra/terraform/$stack" init -backend=false -input=false -lockfile=readonly -no-color
        if ($LASTEXITCODE -ne 0) { throw "Terraform init failed: $stack" }
        & $TerraformPath "-chdir=infra/terraform/$stack" validate -no-color
        if ($LASTEXITCODE -ne 0) { throw "Terraform validate failed: $stack" }
    }
    & $PythonPath scripts/infra/check_static.py
    if ($LASTEXITCODE -ne 0) { throw 'Deployment static contracts failed' }
    & $PythonPath -m unittest discover -s tests/infra -v
    if ($LASTEXITCODE -ne 0) { throw 'Runtime configuration contracts failed' }
    & $ShellCheckPath -s bash scripts/deploy/Deploy-App.sh scripts/deploy/Smoke-Service.sh scripts/infra/Install-Tools.sh
    if ($LASTEXITCODE -ne 0) { throw 'ShellCheck failed' }
    & $ShellCheckPath -s bash .local/terraform-static/user-data.sh
    if ($LASTEXITCODE -ne 0) { throw 'Rendered User Data ShellCheck failed' }
    $checkovScript = & $PythonPath -c 'import pathlib,sysconfig; print(pathlib.Path(sysconfig.get_path("scripts")) / "checkov")'
    & $PythonPath $checkovScript --directory infra/terraform --framework terraform --download-external-modules false --skip-download --compact --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Checkov failed' }
}
finally {
    $env:TF_DATA_DIR = $oldTfData
    $env:PYTHONUTF8 = $oldUtf8
    $env:BC_SKIP_MAPPING = $oldMapping
    Pop-Location
}
