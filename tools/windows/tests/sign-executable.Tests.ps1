$signingScript = Join-Path $PSScriptRoot '..\sign-executable.ps1'
$names = @(
    'WINDOWS_SIGNING_PFX_BASE64', 'WINDOWS_SIGNING_PFX_PASSWORD',
    'WINDOWS_SIGNING_REQUIRED', 'WINDOWS_SIGNING_TIMESTAMP_URL', 'RUNNER_TEMP'
)
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name) }

try {
    Describe 'Optional Windows Authenticode signing' {
        BeforeEach {
            $env:WINDOWS_SIGNING_PFX_BASE64 = [Convert]::ToBase64String([byte[]](1, 2, 3))
            $env:WINDOWS_SIGNING_PFX_PASSWORD = 'test-password-not-a-real-secret'
            $env:WINDOWS_SIGNING_REQUIRED = ''
            $env:WINDOWS_SIGNING_TIMESTAMP_URL = ''
            $env:RUNNER_TEMP = $TestDrive
            $script:exe = Join-Path $TestDrive 'test.exe'
            Set-Content -LiteralPath $script:exe -Value 'not a real executable'
            $global:LearnOnTheRoadSigningTest = @{
                Imported = $false
                SignExitCode = 0
                VerifyExitCode = 0
                Signer = 'ABC123'
                TimestampCertificate = 'timestamp certificate'
                Eku = '1.3.6.1.5.5.7.3.3'
                Calls = @()
            }
            function global:Invoke-SigningTestTool {
                $global:LearnOnTheRoadSigningTest.Calls += ,@($args)
                $global:LASTEXITCODE = if ($args[0] -eq 'sign') {
                    $global:LearnOnTheRoadSigningTest.SignExitCode
                } else {
                    $global:LearnOnTheRoadSigningTest.VerifyExitCode
                }
            }
            Mock Get-ChildItem {
                [pscustomobject]@{
                    FullName = 'Invoke-SigningTestTool'
                    Directory = [pscustomobject]@{ Parent = [pscustomobject]@{ Name = '10.0.26100.0' } }
                }
            } -ParameterFilter { $Path -like '*\x64\signtool.exe' }
            Mock Get-PfxData {
                [pscustomobject]@{
                    EndEntityCertificates = @([pscustomobject]@{
                        Thumbprint = 'ABC123'
                        EnhancedKeyUsageList = @([pscustomobject]@{
                            ObjectId = $global:LearnOnTheRoadSigningTest.Eku
                        })
                    })
                    OtherCertificates = @()
                }
            }
            Mock Import-PfxCertificate { $global:LearnOnTheRoadSigningTest.Imported = $true }
            Mock Test-Path { $global:LearnOnTheRoadSigningTest.Imported } -ParameterFilter { $LiteralPath -like 'Cert:\*' }
            Mock Remove-Item { $global:LearnOnTheRoadSigningTest.Imported = $false } -ParameterFilter { $LiteralPath -like 'Cert:\*' }
            Mock Get-AuthenticodeSignature {
                [pscustomobject]@{
                    Status = 'Valid'
                    SignerCertificate = [pscustomobject]@{ Thumbprint = $global:LearnOnTheRoadSigningTest.Signer }
                    TimeStamperCertificate = $global:LearnOnTheRoadSigningTest.TimestampCertificate
                }
            }
        }

        AfterEach {
            $global:LearnOnTheRoadSigningTest.Imported | Should Be $false
            @(Get-ChildItem -LiteralPath $TestDrive -Filter 'learnontheroad-signing-*').Count | Should Be 0
            Remove-Item Function:\Invoke-SigningTestTool -ErrorAction SilentlyContinue
        }

        It 'keeps unconfigured builds unsigned without needing the SDK' {
            $env:WINDOWS_SIGNING_PFX_BASE64 = ''
            $env:WINDOWS_SIGNING_PFX_PASSWORD = ''
            & $signingScript -Path $script:exe
            Assert-MockCalled Get-ChildItem -Times 0 -Exactly -Scope It -ParameterFilter { $Path -like '*\x64\signtool.exe' }
            Assert-MockCalled Import-PfxCertificate -Times 0 -Exactly -Scope It
        }

        It 'fails closed when signing is required but credentials are absent' {
            $env:WINDOWS_SIGNING_PFX_BASE64 = ''
            $env:WINDOWS_SIGNING_PFX_PASSWORD = ''
            $env:WINDOWS_SIGNING_REQUIRED = 'true'
            { & $signingScript -Path $script:exe } | Should Throw 'Windows signing is required'
        }

        It 'rejects a missing password' {
            $env:WINDOWS_SIGNING_PFX_PASSWORD = ''
            { & $signingScript -Path $script:exe } | Should Throw 'Set both'
        }

        It 'rejects a password without a certificate' {
            $env:WINDOWS_SIGNING_PFX_BASE64 = ''
            { & $signingScript -Path $script:exe } | Should Throw 'Set both'
        }

        It 'rejects timestamp URLs containing credentials' {
            $env:WINDOWS_SIGNING_TIMESTAMP_URL = 'https://user:password@example.com'
            { & $signingScript -Path $script:exe } | Should Throw 'timestamp URL'
        }

        It 'fails clearly when the Windows SDK is missing' {
            Mock Get-ChildItem { @() } -ParameterFilter { $Path -like '*\x64\signtool.exe' }
            { & $signingScript -Path $script:exe } | Should Throw 'signtool.exe is required'
        }

        It 'cleans temporary files after invalid Base64' {
            $env:WINDOWS_SIGNING_PFX_BASE64 = '!invalid!'
            { & $signingScript -Path $script:exe } | Should Throw
            Assert-MockCalled Import-PfxCertificate -Times 0 -Exactly -Scope It
        }

        It 'cleans temporary files when the PFX password is rejected' {
            Mock Get-PfxData { throw 'PFX password rejected' }
            { & $signingScript -Path $script:exe } | Should Throw 'PFX password rejected'
            Assert-MockCalled Import-PfxCertificate -Times 0 -Exactly -Scope It
        }

        It 'rejects certificates without the Code Signing EKU' {
            $global:LearnOnTheRoadSigningTest.Eku = '1.3.6.1.5.5.7.3.1'
            { & $signingScript -Path $script:exe } | Should Throw 'Code Signing EKU'
        }

        It 'never imports or deletes a pre-existing signing certificate' {
            Mock Test-Path { $true } -ParameterFilter { $LiteralPath -eq 'Cert:\CurrentUser\My\ABC123' }
            { & $signingScript -Path $script:exe } | Should Throw 'already exists'
            Assert-MockCalled Import-PfxCertificate -Times 0 -Exactly -Scope It
            Assert-MockCalled Remove-Item -Times 0 -Exactly -Scope It -ParameterFilter { $LiteralPath -like 'Cert:\*' }
        }

        It 'cleans imported keys even after a partially failed import' {
            Mock Import-PfxCertificate { $global:LearnOnTheRoadSigningTest.Imported = $true; throw 'Import failed' }
            { & $signingScript -Path $script:exe } | Should Throw 'Import failed'
            Assert-MockCalled Remove-Item -Times 1 -Exactly -Scope It -ParameterFilter {
                $LiteralPath -eq 'Cert:\CurrentUser\My\ABC123' -and $DeleteKey
            }
        }

        It 'does not fall back to unsigned output after a signing failure' {
            $global:LearnOnTheRoadSigningTest.SignExitCode = 1
            { & $signingScript -Path $script:exe } | Should Throw 'Authenticode signing failed'
            $global:LearnOnTheRoadSigningTest.Calls.Count | Should Be 1
        }

        It 'rejects failed Authenticode verification' {
            $global:LearnOnTheRoadSigningTest.VerifyExitCode = 1
            { & $signingScript -Path $script:exe } | Should Throw 'Authenticode verification failed'
        }

        It 'rejects a different signer' {
            $global:LearnOnTheRoadSigningTest.Signer = 'OTHER'
            { & $signingScript -Path $script:exe } | Should Throw 'configured certificate'
        }

        It 'requires a timestamp even if signtool only warns' {
            $global:LearnOnTheRoadSigningTest.TimestampCertificate = $null
            { & $signingScript -Path $script:exe } | Should Throw 'timestamp'
        }

        It 'signs and verifies using SHA256 without passing the password to signtool' {
            & $signingScript -Path $script:exe
            $global:LearnOnTheRoadSigningTest.Calls.Count | Should Be 2
            ($global:LearnOnTheRoadSigningTest.Calls[0] -join ' ') | Should Match '/fd SHA256 /tr http://timestamp.digicert.com /td SHA256'
            ($global:LearnOnTheRoadSigningTest.Calls[0] -join ' ') | Should Not Match 'test-password'
            ($global:LearnOnTheRoadSigningTest.Calls[1] -join ' ') | Should Match 'verify /pa /all /tw'
            Assert-MockCalled Remove-Item -Times 1 -Exactly -Scope It -ParameterFilter {
                $LiteralPath -eq 'Cert:\CurrentUser\My\ABC123' -and $DeleteKey
            }
        }
    }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name]) }
    Remove-Item Function:\Invoke-SigningTestTool -ErrorAction SilentlyContinue
    Remove-Variable LearnOnTheRoadSigningTest -Scope Global -ErrorAction SilentlyContinue
}
