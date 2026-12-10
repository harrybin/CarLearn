param([string]$Vpk = $env:VPK)
# Proves the vpk signing wiring without a certificate: a stub signer records what vpk asks it to sign.
$ErrorActionPreference = 'Stop'
if (-not $Vpk) { $Vpk = (Get-Command vpk).Source }
. (Join-Path $PSScriptRoot 'velopack-signing.ps1')
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("velopack-sign-check-" + [Guid]::NewGuid().ToString('N'))
try {
    $app = New-Item -ItemType Directory (Join-Path $scratch 'app')
    # vpk skips files that already carry a signature, so use its own unsigned stub binary as sample executables.
    $unsigned = Get-ChildItem (Split-Path -Parent (Get-Command $Vpk).Source) -Recurse -Filter 'stub_x64.exe' | Select-Object -First 1
    if (-not $unsigned) { throw 'vpk stub_x64.exe not found next to vpk' }
    Copy-Item $unsigned.FullName (Join-Path $app 'LearnOnTheRoad-Studio.exe')
    Copy-Item $unsigned.FullName (Join-Path $app 'helper.exe')
    Set-Content (Join-Path $app 'native.dll') 'third-party'
    Set-Content (Join-Path $app 'module.pyd') 'third-party'
    $log = Join-Path $scratch 'signed.txt'
    $stub = Join-Path $scratch 'stub-signer.ps1'
    "param([string]`$Path)`nif (-not (Test-Path -LiteralPath `$Path)) { exit 3 }`nAdd-Content -LiteralPath '$log' (Split-Path -Leaf `$Path)" |
        Set-Content $stub -Encoding utf8NoBOM
    $arguments = @('-x', 'pack', '--packId', 'SignCheck', '--packVersion', '1.0.0', '--packDir', $app,
        '--mainExe', 'LearnOnTheRoad-Studio.exe', '--channel', 'win-test', '--delta', 'None', '--noPortable',
        '--skipVeloAppCheck', '--outputDir', (Join-Path $scratch 'out')) + (Get-VelopackSignArguments $stub)
    & $Vpk @arguments
    if ($LASTEXITCODE -ne 0) { throw "vpk pack with stub signer failed: $LASTEXITCODE" }
    $signed = @(Get-Content -LiteralPath $log)
    # Update.exe travels as Squirrel.exe inside the package.
    foreach ($required in 'Squirrel.exe', 'helper.exe', 'SignCheck-win-test-Setup.exe') {
        if ($signed -notcontains $required) { throw "vpk did not sign $required; signed: $($signed -join ', ')" }
    }
    foreach ($excluded in 'LearnOnTheRoad-Studio.exe', 'native.dll', 'module.pyd') {
        if ($signed -contains $excluded) { throw "vpk signed excluded file $excluded" }
    }
    Write-Host "Velopack signing wiring passed: $($signed -join ', ')"
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
}
