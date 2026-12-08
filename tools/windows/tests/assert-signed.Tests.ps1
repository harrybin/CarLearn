$assertScript = Join-Path $PSScriptRoot '..\assert-signed.ps1'

Describe 'Authenticode release gate' {
    BeforeEach {
        $script:setup = Join-Path $TestDrive 'setup.exe'
        $script:program = Join-Path $TestDrive 'program.exe'
        Set-Content -LiteralPath $script:setup, $script:program -Value 'not a real executable'
        $global:LearnOnTheRoadAssertTest = @{}
        Mock Get-AuthenticodeSignature {
            $state = $global:LearnOnTheRoadAssertTest[(Split-Path -Leaf $LiteralPath)]
            if (-not $state) { $state = @{} }
            [pscustomobject]@{
                Status = if ($state.Status) { $state.Status } else { 'Valid' }
                SignerCertificate = [pscustomobject]@{ Thumbprint = if ($state.Signer) { $state.Signer } else { 'ABC123' } }
                TimeStamperCertificate = if ($state.NoTimestamp) { $null } else { 'timestamp certificate' }
            }
        }
    }

    AfterEach { Remove-Variable LearnOnTheRoadAssertTest -Scope Global -ErrorAction SilentlyContinue }

    It 'accepts timestamped signatures from one certificate' {
        { & $assertScript -Path $script:program, $script:setup } | Should Not Throw
    }

    It 'rejects an unsigned setup' {
        $global:LearnOnTheRoadAssertTest['setup.exe'] = @{ Status = 'NotSigned' }
        { & $assertScript -Path $script:program, $script:setup } | Should Throw 'setup.exe is not validly signed'
    }

    It 'rejects a signature without timestamp' {
        $global:LearnOnTheRoadAssertTest['setup.exe'] = @{ NoTimestamp = $true }
        { & $assertScript -Path $script:program, $script:setup } | Should Throw 'no Authenticode timestamp'
    }

    It 'rejects files signed by different certificates' {
        $global:LearnOnTheRoadAssertTest['setup.exe'] = @{ Signer = 'OTHER' }
        { & $assertScript -Path $script:program, $script:setup } | Should Throw 'different certificate'
    }

    It 'rejects a missing file' {
        { & $assertScript -Path (Join-Path $TestDrive 'missing.exe') } | Should Throw
    }
}
