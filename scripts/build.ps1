$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed" }
python -m PyInstaller --clean --noconfirm studio.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }
$folder = (Resolve-Path 'dist/AULA-RGB-Studio').Path
$testRoot = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$old = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = $testRoot.FullName
    $app = Start-Process -FilePath "$folder/AULA-RGB-Studio.exe" -ArgumentList '--demo','--smoke' -WorkingDirectory $testRoot.FullName -PassThru
    if (-not $app.WaitForExit(60000)) {
        Stop-Process -Id $app.Id -ErrorAction SilentlyContinue
        throw "Demo timeout"
    }
    if ($app.ExitCode -ne 0 -or -not (Test-Path "$testRoot/studio-smoke.png")) { throw "Packaged smoke test failed" }
} finally {
    $env:LOCALAPPDATA = $old
}
Compress-Archive -Path $folder -DestinationPath 'dist/AULA-RGB-Studio-win-x64.zip' -Force
