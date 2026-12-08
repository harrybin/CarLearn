param(
    [Parameter(Mandatory)]
    [string]$Path
)

$ErrorActionPreference = 'Stop'
$file = (Resolve-Path -LiteralPath $Path).Path
$hasCertificate = -not [string]::IsNullOrWhiteSpace($env:WINDOWS_SIGNING_PFX_BASE64)
$hasPassword = -not [string]::IsNullOrWhiteSpace($env:WINDOWS_SIGNING_PFX_PASSWORD)
if (-not $hasCertificate -and -not $hasPassword) {
    if ($env:WINDOWS_SIGNING_REQUIRED -eq 'true') {
        throw 'Windows signing is required, but WINDOWS_SIGNING_PFX_BASE64 and WINDOWS_SIGNING_PFX_PASSWORD are missing.'
    }
    Write-Host 'Windows signing is not configured; leaving the EXE unsigned.'
    return
}
if (-not $hasCertificate -or -not $hasPassword) {
    throw 'Set both WINDOWS_SIGNING_PFX_BASE64 and WINDOWS_SIGNING_PFX_PASSWORD, or neither.'
}
if ([string]::IsNullOrWhiteSpace($env:RUNNER_TEMP)) {
    throw 'Signing requires RUNNER_TEMP on a disposable Windows CI runner.'
}
$timestamp = $env:WINDOWS_SIGNING_TIMESTAMP_URL
if ([string]::IsNullOrWhiteSpace($timestamp)) {
    $timestamp = 'http://timestamp.digicert.com'
}
$timestampUri = $null
if (-not [Uri]::TryCreate($timestamp, [UriKind]::Absolute, [ref]$timestampUri) -or
    $timestampUri.Scheme -notin @('http', 'https') -or $timestampUri.UserInfo) {
    throw 'WINDOWS_SIGNING_TIMESTAMP_URL must be an absolute HTTP(S) timestamp URL without credentials.'
}
$sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
$signTool = Get-ChildItem -Path "$sdk\*\x64\signtool.exe" |
    Sort-Object { [version]$_.Directory.Parent.Name } -Descending |
    Select-Object -First 1 -ExpandProperty FullName
if (-not $signTool) { throw 'Windows SDK x64 signtool.exe is required for signing.' }

$directory = Join-Path $env:RUNNER_TEMP ("learnontheroad-signing-" + [Guid]::NewGuid().ToString('N'))
$pfx = Join-Path $directory 'certificate.pfx'
$newThumbprints = @()
try {
    New-Item -ItemType Directory -Path $directory | Out-Null
    $acl = Get-Acl -LiteralPath $directory
    $acl.SetAccessRuleProtection($true, $false)
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'
    )
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $directory -AclObject $acl
    [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:WINDOWS_SIGNING_PFX_BASE64))
    $password = ConvertTo-SecureString $env:WINDOWS_SIGNING_PFX_PASSWORD -AsPlainText -Force
    $data = Get-PfxData -FilePath $pfx -Password $password
    $leaves = @($data.EndEntityCertificates)
    if ($leaves.Count -ne 1 -or
        '1.3.6.1.5.5.7.3.3' -notin @($leaves[0].EnhancedKeyUsageList.ObjectId)) {
        throw 'The PFX must contain exactly one end-entity certificate with the Code Signing EKU.'
    }
    $thumbprint = $leaves[0].Thumbprint
    if (Test-Path -LiteralPath "Cert:\CurrentUser\My\$thumbprint") {
        throw 'The signing certificate already exists on this runner; use a disposable runner.'
    }
    $newThumbprints = @(@($data.EndEntityCertificates) + @($data.OtherCertificates) |
        Where-Object { $_ -and -not (Test-Path -LiteralPath "Cert:\CurrentUser\My\$($_.Thumbprint)") } |
        ForEach-Object { $_.Thumbprint })
    Import-PfxCertificate -FilePath $pfx -Password $password -CertStoreLocation 'Cert:\CurrentUser\My' | Out-Null
    # Select the imported key by thumbprint so the password never appears in process arguments.
    & $signTool sign /sha1 $thumbprint /s My /fd SHA256 /tr $timestamp /td SHA256 $file
    if ($LASTEXITCODE -ne 0) { throw "Authenticode signing failed with exit code $LASTEXITCODE." }
    & $signTool verify /pa /all /tw $file
    if ($LASTEXITCODE -ne 0) { throw "Authenticode verification failed with exit code $LASTEXITCODE." }
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne $thumbprint -or
        -not $signature.TimeStamperCertificate) {
        throw 'The EXE must have a valid signature from the configured certificate and a timestamp.'
    }
    Write-Host 'Windows EXE signed and verified (SHA-256, RFC 3161 timestamp).'
} finally {
    try {
        foreach ($thumbprint in $newThumbprints) {
            $certificatePath = "Cert:\CurrentUser\My\$thumbprint"
            if (Test-Path -LiteralPath $certificatePath) {
                Remove-Item -LiteralPath $certificatePath -DeleteKey -Force
            }
        }
    } finally {
        if (Test-Path -LiteralPath $directory) {
            Remove-Item -LiteralPath $directory -Recurse -Force
        }
    }
}
