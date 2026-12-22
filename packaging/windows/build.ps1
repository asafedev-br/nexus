# Gera as duas versões para Windows em dist/: portátil (um .exe) e instalador.
# Requer Python 3.11+ e Inno Setup 6.
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $root

function Invoke-Step([string]$exe) {
    & $exe @args
    if ($LASTEXITCODE -ne 0) { throw "falhou: $exe $args" }
}

$python = "$root\.venv-build\Scripts\python.exe"
if (-not (Test-Path $python)) { Invoke-Step python -m venv .venv-build }
Invoke-Step $python -m pip install --quiet ".[build]"

$version = Invoke-Step $python -c "from importlib.metadata import version; print(version('nexus-system-intelligence'))"

# Só o que o painel ao vivo usa: os dados de demonstração ficam fora.
$web = "$root\build\web"
if (Test-Path $web) { Remove-Item $web -Recurse -Force }
Copy-Item "$root\web" $web -Recurse
Remove-Item "$web\demo.json", "$web\care.json", "$web\health.json" -ErrorAction SilentlyContinue

$common = @(
    "-m", "PyInstaller", "--noconfirm", "--clean", "--name", "NEXUS", "--windowed", "--icon", "$PSScriptRoot\nexus.ico",
    "--add-data", "$web;web",
    "--copy-metadata", "nexus-system-intelligence",
    "--collect-submodules", "uvicorn", "--collect-submodules", "websockets",
    "--specpath", "$root\build", "--paths", $root
)
$entry = "$PSScriptRoot\nexus_app.py"
Invoke-Step $python @common --onedir --workpath build\work-onedir --distpath build\onedir $entry
Invoke-Step $python @common --onefile --workpath build\work-onefile --distpath dist $entry
Move-Item "dist\NEXUS.exe" "dist\NEXUS-$version-portatil.exe" -Force

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 não encontrado" }
Invoke-Step $iscc "/DVersion=$version" "$PSScriptRoot\nexus.iss"
Get-ChildItem dist
