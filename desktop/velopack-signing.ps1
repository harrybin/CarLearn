# vpk pack arguments that sign Velopack's executables through one signing script, shared by build.ps1 and
# test-velopack-signing.ps1. The Studio EXE is signed before packing; DLL/PYD files are third-party and stay as built.
function Get-VelopackSignArguments([Parameter(Mandatory)][string]$Signer) {
    # One file at a time: sign-executable.ps1 imports and removes the certificate per call. Reuse this PowerShell
    # host: a child powershell.exe would inherit an incompatible pwsh PSModulePath. vpk quotes {{file}} itself.
    $shell = (Get-Process -Id $PID).Path
    @('--signParallel', '1', '--signExclude', '(\.(dll|pyd)$|(^|[\\/])LearnOnTheRoad-Studio\.exe$)',
        '--signTemplate', "`"$shell`" -NoProfile -ExecutionPolicy Bypass -File `"$Signer`" -Path {{file}}")
}
