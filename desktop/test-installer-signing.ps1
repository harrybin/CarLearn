param([string]$Iscc = $env:ISCC)

# Proves installer.iss hands both the setup and the embedded uninstaller to the sign tool,
# without a certificate: a stub records each file Inno Setup asks it to sign.
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Iscc)) { $Iscc = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("learnontheroad-inno-sign-" + [Guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path (Join-Path $scratch 'assets'), (Join-Path $scratch 'dist\LearnOnTheRoad-Studio') | Out-Null
    Copy-Item (Join-Path $PSScriptRoot 'installer.iss') $scratch
    Copy-Item (Join-Path $PSScriptRoot 'assets\learnontheroad.ico') (Join-Path $scratch 'assets')
    Set-Content (Join-Path $scratch 'dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe') 'placeholder'
    $log = Join-Path $scratch 'signed.log'
    $stub = Join-Path $scratch 'stub.ps1'
    # Inno Setup rejects files without a signature, so the stub really signs with a throwaway certificate.
    $certificate = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=LearnOnTheRoad installer signing test' `
        -CertStoreLocation 'Cert:\CurrentUser\My' -NotAfter (Get-Date).AddDays(1)
    Set-Content $stub @"
param([string]`$Path)
`$certificate = Get-Item -LiteralPath 'Cert:\CurrentUser\My\$($certificate.Thumbprint)'
# Set-AuthenticodeSignature needs a known extension; Inno Setup passes the uninstaller as a .tmp file.
`$copy = Join-Path '$scratch' ([Guid]::NewGuid().ToString('N') + '.exe')
Copy-Item -LiteralPath `$Path -Destination `$copy
if (-not (Set-AuthenticodeSignature -LiteralPath `$copy -Certificate `$certificate -HashAlgorithm SHA256).SignerCertificate) { exit 1 }
Copy-Item -LiteralPath `$copy -Destination `$Path -Force
Add-Content -LiteralPath '$log' -Value (Split-Path -Leaf `$Path)
"@
    Push-Location $scratch
    try {
        $shell = (Get-Process -Id $PID).Path
        & $Iscc /Q /DAppVersion=0.0.0 /DSignSetup `
            "/Slearnontheroad=`$q$shell`$q -NoProfile -ExecutionPolicy Bypass -File `$q$stub`$q -Path `$f" installer.iss
        if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }
        $signed = @(Get-Content -LiteralPath $log)
        if (-not ($signed -like 'uninst*')) { throw "Uninstaller was not signed: $signed" }
        if ('LearnOnTheRoad-Studio-Setup-windows-x64.exe' -notin $signed) { throw "Setup was not signed: $signed" }
        & $Iscc /Q /DAppVersion=0.0.0 installer.iss
        if ($LASTEXITCODE -ne 0) { throw "Unsigned ISCC build failed with exit code $LASTEXITCODE" }
    } finally {
        Pop-Location
    }
    Write-Host 'Inno Setup signs the setup and the uninstaller when a sign tool is configured.'
} finally {
    if ($certificate) { Remove-Item -LiteralPath "Cert:\CurrentUser\My\$($certificate.Thumbprint)" -DeleteKey -Force }
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
}
