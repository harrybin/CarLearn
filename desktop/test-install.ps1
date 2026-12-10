param(
    [string]$Setup = '',
    [switch]$RequireSignature
)
$ErrorActionPreference = 'Stop'
if (-not $Setup) {
    $found = @(Get-ChildItem (Join-Path $PSScriptRoot 'dist') -Filter 'LearnOnTheRoad-Studio-Setup-*-windows-*.exe')
    if ($found.Count -ne 1) { throw "Pass -Setup; found $($found.Count) setups in dist" }
    $Setup = $found[0].FullName
}
$setupPath = (Resolve-Path -LiteralPath $Setup).Path
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("studio-setup-check-" + [Guid]::NewGuid().ToString('N'))
$install = Join-Path $scratch 'program'
$data = Join-Path $scratch 'user-data'
New-Item -ItemType Directory -Path $scratch, $data | Out-Null

function Invoke-SetupCheck {
    $process = Start-Process $setupPath -ArgumentList @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/ISOLATEDTEST',
        "/DIR=`"$install`"", "/LOG=`"$scratch\setup.log`""
    ) -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Isolated setup failed: $($process.ExitCode); see $scratch\setup.log" }
}

try {
    Invoke-SetupCheck
    $exe = Join-Path $install 'LearnOnTheRoad-Studio.exe'
    $manifest = Get-Content -Raw (Join-Path $install 'studio-install.json') | ConvertFrom-Json
    if ($setupPath -notmatch "-windows-$($manifest.architecture)\.exe$") {
        throw "Setup $setupPath installed a $($manifest.architecture) build"
    }
    if ($RequireSignature) {
        & (Join-Path $PSScriptRoot '..\tools\windows\assert-signed.ps1') -Path @(
            $setupPath, $exe, (Join-Path $install 'unins000.exe')
        )
    }
    # No developer Python/Node/venv in PATH; the installed application loads its own runtime.
    $oldPath = $env:PATH
    $oldHome = $env:CARLEARN_DESKTOP_HOME
    $oldStudioHome = $env:CARLEARN_STUDIO_HOME
    try {
        $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
        $env:CARLEARN_DESKTOP_HOME = $data
        $env:CARLEARN_STUDIO_HOME = $data
        & $exe --gui-smoke
        if ($LASTEXITCODE -ne 0) { throw 'Fresh setup GUI initialization failed' }
        $assembly = Join-Path $install '_internal\webview\lib\Microsoft.Web.WebView2.Core.dll'
        Move-Item -LiteralPath $assembly -Destination "$assembly.missing"
        $errorText = (& $exe --gui-smoke 2>&1 | Out-String)
        if ($LASTEXITCODE -eq 0 -or $errorText -notmatch 'Microsoft.Web.WebView2.Core.dll') {
            throw 'Missing managed assembly was not diagnosed'
        }
        Move-Item -LiteralPath "$assembly.missing" -Destination $assembly
        Set-Content (Join-Path $data 'settings.json') '{"language":"en"}'
        Set-Content (Join-Path $data 'course.clpkg') 'preserved course'
        Set-Content (Join-Path $data 'resume.json') 'preserved resume state'
        Set-Content (Join-Path $install 'user-notes.txt') 'unrelated user file'
        $before = @(Get-ChildItem $data -File | Get-FileHash | Select-Object -ExpandProperty Hash)
        Invoke-SetupCheck
        & $exe --gui-smoke
        if ($LASTEXITCODE -ne 0) { throw 'Upgraded setup GUI initialization failed' }
        $after = @(Get-ChildItem $data -File | Get-FileHash | Select-Object -ExpandProperty Hash)
        if (Compare-Object $before $after) { throw 'Upgrade modified user data' }
        $uninstall = Start-Process (Join-Path $install 'unins000.exe') -ArgumentList @(
            '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'
        ) -PassThru -Wait
        if ($uninstall.ExitCode -ne 0) { throw "Uninstall failed: $($uninstall.ExitCode)" }
        $after = @(Get-ChildItem $data -File | Get-FileHash | Select-Object -ExpandProperty Hash)
        if (Compare-Object $before $after) { throw 'Uninstall modified user data' }
        if (-not (Test-Path (Join-Path $install 'user-notes.txt'))) { throw 'Uninstall removed an unrelated file' }
        if (Test-Path $exe) { throw 'Uninstall did not remove application files' }
    } finally {
        $env:PATH = $oldPath
        $env:CARLEARN_DESKTOP_HOME = $oldHome
        $env:CARLEARN_STUDIO_HOME = $oldStudioHome
    }
    Write-Host 'Isolated setup, real GUI startup, missing-DLL diagnosis, upgrade and uninstall checks passed.'
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
