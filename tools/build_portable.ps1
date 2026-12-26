param(
    [string]$Version = "1.1.0"
)

$ErrorActionPreference = "Stop"

function Assert-Ok($StepName) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED at: $StepName (exit code $LASTEXITCODE)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

$RepoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$PyInstallerExe = Join-Path $RepoRoot "backend\.venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $PyInstallerExe)) {
    throw "PyInstaller not found at $PyInstallerExe. Run: backend\.venv\Scripts\pip.exe install pyinstaller"
}
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "Rust is missing: install it from https://rustup.rs, with the C++ part of Visual Studio Build Tools"
}

Write-Host "=== 1. Build Offline Frontend SPA ===" -ForegroundColor Cyan
Push-Location (Join-Path $RepoRoot "frontend")
try {
    npm run build
    Assert-Ok "frontend npm run build"
} finally {
    Pop-Location
}

Write-Host "=== 2a. Build the window, ExamGuard.exe (Tauri) ===" -ForegroundColor Cyan
Push-Location (Join-Path $RepoRoot "desktop\tauri")
try {
    & (Join-Path $RepoRoot "frontend\node_modules\.bin\tauri.cmd") build --no-bundle
    Assert-Ok "tauri build"
} finally {
    Pop-Location
}

Write-Host "=== 2b. Build the server (PyInstaller) ===" -ForegroundColor Cyan
$DistDir = Join-Path $RepoRoot "dist"
$BuildDir = Join-Path $RepoRoot "build\pyinstaller"
$ServerDir = Join-Path $RepoRoot "build\server"
$ReleaseDir = Join-Path $DistDir "release"
New-Item -ItemType Directory -Force -Path $DistDir, $BuildDir, $ReleaseDir | Out-Null

Push-Location $RepoRoot
try {
    & $PyInstallerExe --noconfirm --clean --distpath $ServerDir --workpath $BuildDir (Join-Path $RepoRoot "desktop\examguard.spec")
    Assert-Ok "pyinstaller examguard.spec"
} finally {
    Pop-Location
}

$BundleDir = Join-Path $DistDir "ExamGuard"
# Start clean, but never touch exam data someone made by opening the program right here.
New-Item -ItemType Directory -Force -Path $BundleDir | Out-Null
Get-ChildItem -Force $BundleDir | Where-Object Name -ne "ExamGuardData" | Remove-Item -Recurse -Force
Copy-Item -Recurse (Join-Path $ServerDir "examguard-server") (Join-Path $BundleDir "examguard-server")
$ExePath = Join-Path $BundleDir "ExamGuard.exe"
Copy-Item (Join-Path $RepoRoot "desktop\tauri\target\release\examguard.exe") $ExePath
if (-not (Test-Path $ExePath)) {
    throw "Executable missing after build: $ExePath"
}

Write-Host "=== 3. Smoke Check Built EXE Version ===" -ForegroundColor Cyan
# A window program: PowerShell waits for it, and sees its answer, only through a pipe.
$VerOut = & $ExePath --version | Out-String
Assert-Ok "ExamGuard.exe --version"
if ($VerOut.Trim() -ne "ExamGuard $Version") { throw "Unexpected answer to --version: '$VerOut'" }
Write-Host "Version check: $VerOut" -ForegroundColor Green

Write-Host "=== 4. Bundle Offline Guides, Samples & Release Archive ===" -ForegroundColor Cyan
$DocsTarget = Join-Path $BundleDir "docs"
New-Item -ItemType Directory -Force -Path $DocsTarget | Out-Null
foreach ($DocName in @("LAN_AP_GUIDE.md", "TEACHER_QUICKSTART.md", "STUDENT_QUICKSTART.md", "RELEASE_CHECKLIST.md")) {
    $SrcDoc = Join-Path $RepoRoot "docs\$DocName"
    if (Test-Path $SrcDoc) {
        Copy-Item -Force $SrcDoc (Join-Path $DocsTarget $DocName)
    }
}
if (Test-Path (Join-Path $RepoRoot "CHANGELOG.md")) {
    Copy-Item -Force (Join-Path $RepoRoot "CHANGELOG.md") (Join-Path $BundleDir "CHANGELOG.md")
}
if (Test-Path (Join-Path $RepoRoot "ExamGuard.bat")) {
    Copy-Item -Force (Join-Path $RepoRoot "ExamGuard.bat") (Join-Path $BundleDir "ExamGuard.bat")
}

& (Join-Path $RepoRoot "backend\.venv\Scripts\python.exe") (Join-Path $RepoRoot "tools\collect_licenses.py") (Join-Path $BundleDir "THIRD_PARTY_LICENSES.txt")
Assert-Ok "collect_licenses.py"

$SamplesTarget = Join-Path $BundleDir "samples"
New-Item -ItemType Directory -Force -Path $SamplesTarget | Out-Null
$SrcSamples = Join-Path $RepoRoot "samples"
if (Test-Path $SrcSamples) {
    Copy-Item -Recurse -Force (Join-Path $SrcSamples "*") $SamplesTarget
}

$ZipName = "ExamGuard-v$Version-win64-portable.zip"
$ZipPath = Join-Path $ReleaseDir $ZipName
if (Test-Path $ZipPath) {
    Remove-Item -Force $ZipPath
}

$Content = Get-ChildItem -Force $BundleDir | Where-Object Name -ne "ExamGuardData" | ForEach-Object FullName
Compress-Archive -Path $Content -DestinationPath $ZipPath -CompressionLevel Optimal
$HashObj = Get-FileHash -Path $ZipPath -Algorithm SHA256
$ShaLine = "$($HashObj.Hash.ToLowerInvariant())  $ZipName"
$ShaPath = "$ZipPath.sha256"
Set-Content -Path $ShaPath -Value $ShaLine -Encoding utf8

Write-Host "=== Portable Release Built Cleanly ===" -ForegroundColor Green
Write-Host "Bundle dir : $BundleDir"
Write-Host "Archive    : $ZipPath"
Write-Host "SHA-256    : $ShaLine"
