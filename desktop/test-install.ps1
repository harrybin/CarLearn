param(
    [string]$Setup = '',
    # vpk output directory holding this build's full nupkg; the update test applies it over an older install.
    [string]$Feed = '',
    [string]$Vpk = $env:VPK,
    [switch]$RequireSignature
)
# Isolated Velopack install, update, reinstall and uninstall of a built Studio. Installs register the app for the
# current user (uninstall entry, Start menu shortcut) until the final uninstall, so run this on disposable runners.
$ErrorActionPreference = 'Stop'
$dist = Join-Path $PSScriptRoot 'dist'
if (-not $Setup) {
    $found = @(Get-ChildItem $dist -Filter 'LearnOnTheRoad-Studio-Setup-*-windows-*.exe')
    if ($found.Count -ne 1) { throw "Pass -Setup; found $($found.Count) setups in dist" }
    $Setup = $found[0].FullName
}
if (-not $Feed) { $Feed = Join-Path $dist 'velopack' }
if (-not $Vpk) { $Vpk = (Get-Command vpk).Source }
$setupPath = (Resolve-Path -LiteralPath $Setup).Path
if ((Split-Path -Leaf $setupPath) -notmatch '^LearnOnTheRoad-Studio-Setup-(\d+\.\d+\.\d+)-windows-(x64|arm64)\.exe$') {
    throw "Unexpected setup name: $setupPath"
}
$version, $arch = $Matches[1], $Matches[2]
$package = Join-Path $Feed "LearnOnTheRoadStudio-$version-win-$arch-full.nupkg"
if (-not (Test-Path -LiteralPath $package)) { throw "Update package missing: $package" }
$older = '0.0.1'
if ([version]$version -le [version]$older) { throw "Version $version must be newer than the test base $older" }
$machineIds = @{ x64 = 0x8664; arm64 = 0xAA64 }

function Get-PeMachine([string]$Path) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    [BitConverter]::ToUInt16($bytes, [BitConverter]::ToInt32($bytes, 0x3C) + 4)
}

$scratch = Join-Path ([IO.Path]::GetTempPath()) ("studio-setup-check-" + [Guid]::NewGuid().ToString('N'))
$root = Join-Path $scratch 'LearnOnTheRoadStudio'
$data = Join-Path $scratch 'user-data'
$exe = Join-Path $root 'current\LearnOnTheRoad-Studio.exe'
$update = Join-Path $root 'Update.exe'
New-Item -ItemType Directory -Path $scratch, $data | Out-Null

function Install-Setup([string]$Path, [string]$Name) {
    $process = Start-Process $Path -ArgumentList @('--silent', '--installto', "`"$root`"", '--log', "`"$scratch\$Name.log`"") -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "$Name failed: $($process.ExitCode); see $scratch\$Name.log" }
    # Install hooks (--veloapp-install) must exit by themselves; a silent setup never starts the app.
    $left = @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($root, 'OrdinalIgnoreCase') })
    if ($left) { throw "$Name left Studio processes running: $($left.Path -join ', ')" }
}

function Assert-Installed([string]$Expected, [string]$Step) {
    $manifest = Get-Content -Raw (Join-Path $root 'current\studio-install.json') | ConvertFrom-Json
    if ($manifest.architecture -ne $arch) { throw "$Step installed a $($manifest.architecture) build" }
    $installed = (Get-Content -Raw (Join-Path $root 'current\sq.version'))
    if ($installed -notmatch "<version>$([regex]::Escape($Expected))</version>") { throw "$Step did not install $Expected" }
    foreach ($binary in $exe, $update) {
        if ((Get-PeMachine $binary) -ne $machineIds[$arch]) { throw "$binary is not a native $arch binary" }
    }
    & $exe --gui-smoke
    if ($LASTEXITCODE -ne 0) { throw "$Step GUI initialization failed" }
}

function Get-DataHashes { @(Get-ChildItem $data -File -Recurse | Get-FileHash | Select-Object -ExpandProperty Hash) }

function Uninstall-Studio([string]$Step) {
    $process = Start-Process $update -ArgumentList @('uninstall', '--silent', '--log', "`"$scratch\$Step.log`"") -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "$Step failed: $($process.ExitCode); see $scratch\$Step.log" }
    if (Test-Path $exe) { throw "$Step did not remove application files" }
}

$oldPath = $env:PATH
$oldHome = $env:CARLEARN_DESKTOP_HOME
$oldStudioHome = $env:CARLEARN_STUDIO_HOME
try {
    if ((Get-PeMachine $setupPath) -ne $machineIds[$arch]) { throw "$setupPath is not a native $arch setup" }
    # Older release from the same payload, so the real package of this build is applied as an update.
    . (Join-Path $PSScriptRoot 'velopack.ps1')
    $runtime = Get-VelopackRuntimeArguments $arch
    & $Vpk -x pack @runtime --packId LearnOnTheRoadStudio --packVersion $older --packTitle 'LearnOnTheRoad Studio' `
        --packDir (Join-Path $dist 'LearnOnTheRoad-Studio') --mainExe LearnOnTheRoad-Studio.exe --channel "win-$arch" `
        --shortcuts StartMenuRoot --delta None --noPortable --skipVeloAppCheck --outputDir (Join-Path $scratch 'older')
    if ($LASTEXITCODE -ne 0) { throw "vpk pack $older failed: $LASTEXITCODE" }

    # No developer Python/Node/venv in PATH; the installed application loads its own runtime.
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:CARLEARN_DESKTOP_HOME = $data
    $env:CARLEARN_STUDIO_HOME = $data
    Install-Setup (Join-Path $scratch "older\LearnOnTheRoadStudio-win-$arch-Setup.exe") 'install-older'
    Assert-Installed $older 'Older setup'
    Set-Content (Join-Path $data 'settings.json') '{"language":"en"}'
    Set-Content (Join-Path $data 'course.clpkg') 'preserved course'
    Set-Content (Join-Path $data 'resume.json') 'preserved resume state'
    $before = Get-DataHashes

    # The same Update.exe call the in-app updater makes after the user confirms, with the package Velopack downloaded.
    New-Item -ItemType Directory -Force (Join-Path $root 'packages') | Out-Null
    $staged = Join-Path $root "packages\$(Split-Path -Leaf $package)"
    Copy-Item -LiteralPath $package -Destination $staged
    $process = Start-Process $update -ArgumentList @('apply', '--silent', '--norestart', '--package', "`"$staged`"", '--log', "`"$scratch\apply.log`"") -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Update apply failed: $($process.ExitCode); see $scratch\apply.log" }
    Assert-Installed $version 'Update'
    if (Compare-Object $before (Get-DataHashes)) { throw 'Update modified user data' }
    Uninstall-Studio 'uninstall-updated'
    if (Compare-Object $before (Get-DataHashes)) { throw 'Uninstall modified user data' }

    Install-Setup $setupPath 'install'
    Assert-Installed $version 'Fresh setup'
    if ($RequireSignature) {
        & (Join-Path $PSScriptRoot '..\tools\windows\assert-signed.ps1') -Path @($setupPath, $exe, $update)
    }
    $assembly = Join-Path $root 'current\_internal\webview\lib\Microsoft.Web.WebView2.Core.dll'
    Move-Item -LiteralPath $assembly -Destination "$assembly.missing"
    $errorText = (& $exe --gui-smoke 2>&1 | Out-String)
    if ($LASTEXITCODE -eq 0 -or $errorText -notmatch 'Microsoft.Web.WebView2.Core.dll') {
        throw 'Missing managed assembly was not diagnosed'
    }
    # Running the setup again repairs the installation.
    Install-Setup $setupPath 'reinstall'
    Assert-Installed $version 'Reinstall'
    if (Compare-Object $before (Get-DataHashes)) { throw 'Reinstall modified user data' }
    Uninstall-Studio 'uninstall'
    if (Compare-Object $before (Get-DataHashes)) { throw 'Uninstall modified user data' }
    Write-Host "Velopack $arch install, update $older -> $version, repair, real GUI startup, missing-DLL diagnosis and uninstall checks passed; user data preserved."
} finally {
    $env:PATH = $oldPath
    $env:CARLEARN_DESKTOP_HOME = $oldHome
    $env:CARLEARN_STUDIO_HOME = $oldStudioHome
    if (Test-Path $update) { Start-Process $update -ArgumentList 'uninstall', '--silent' -Wait -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
}
