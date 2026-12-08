$ErrorActionPreference = 'Stop'
Import-Module Pester -RequiredVersion 3.4.0
$result = Invoke-Pester -Script (Join-Path $PSScriptRoot 'tests') -PassThru
if ($result.FailedCount -ne 0) { exit 1 }
