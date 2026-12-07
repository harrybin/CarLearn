$ErrorActionPreference = 'Stop'
Import-Module Pester -RequiredVersion 3.4.0
$result = Invoke-Pester -Script (Join-Path $PSScriptRoot 'tests\sign-executable.Tests.ps1') -PassThru
if ($result.FailedCount -ne 0) { exit 1 }
