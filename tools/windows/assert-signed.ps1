param(
    [Parameter(Mandatory)]
    [string[]]$Path
)

# Fails unless every file has a valid, timestamped Authenticode signature from one common signer.
$ErrorActionPreference = 'Stop'
$signer = $null
foreach ($item in $Path) {
    $file = (Resolve-Path -LiteralPath $item).Path
    $name = Split-Path -Leaf $file
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid') { throw "$name is not validly signed (status: $($signature.Status))." }
    if (-not $signature.TimeStamperCertificate) { throw "$name has no Authenticode timestamp." }
    $thumbprint = $signature.SignerCertificate.Thumbprint
    if ($null -eq $signer) { $signer = $thumbprint }
    elseif ($thumbprint -ne $signer) { throw "$name is signed by a different certificate." }
    Write-Host "$name has a valid, timestamped signature."
}
