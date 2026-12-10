# vpk pack settings shared by build.ps1, test-install.ps1 and test-velopack-signing.ps1.

# Velopack's Setup checks these prerequisites: WebView2 Evergreen and .NET Framework 4.6.2 (x64) / 4.8.1 (native ARM64
# hosting), on Windows 10 1607 x64 or Windows 11 ARM64 and later. The runtime also selects native Setup/Update binaries.
function Get-VelopackRuntimeArguments([Parameter(Mandatory)][ValidateSet('x64', 'arm64')][string]$Arch) {
    $requirements = @{
        x64 = @{ runtime = 'win10.0.14393-x64'; framework = 'webview2,net462' }
        arm64 = @{ runtime = 'win10.0.22000-arm64'; framework = 'webview2,net481' }
    }[$Arch]
    @('--runtime', $requirements.runtime, '--framework', $requirements.framework)
}

# Signs Velopack's executables through one signing script. The Studio EXE is signed before packing; DLL/PYD files are
# third-party and stay as built.
function Get-VelopackSignArguments([Parameter(Mandatory)][string]$Signer) {
    # One file at a time: sign-executable.ps1 imports and removes the certificate per call. Reuse this PowerShell
    # host: a child powershell.exe would inherit an incompatible pwsh PSModulePath. vpk quotes {{file}} itself.
    $shell = (Get-Process -Id $PID).Path
    @('--signParallel', '1', '--signExclude', '(\.(dll|pyd)$|(^|[\\/])LearnOnTheRoad-Studio\.exe$)',
        '--signTemplate', "`"$shell`" -NoProfile -ExecutionPolicy Bypass -File `"$Signer`" -Path {{file}}")
}
