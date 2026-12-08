$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}

Invoke-Checked npm @('ci', '--no-audit', '--no-fund')
Invoke-Checked npm @('run', 'build')
Invoke-Checked uv @('sync', '--locked')
$version = $env:RELEASE_VERSION
if ([string]::IsNullOrWhiteSpace($version)) {
    $version = (& uv run python -c 'from importlib.metadata import version; print(version("learnontheroad-desktop"))').Trim()
}
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid release version: $version" }
$iscc = $env:ISCC
if ([string]::IsNullOrWhiteSpace($iscc)) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { $iscc = $command.Source }
    else { $iscc = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
}
if (-not (Test-Path -LiteralPath $iscc)) { throw 'Inno Setup 6 is required. Install it from https://jrsoftware.org/isinfo.php or set ISCC to ISCC.exe.' }
$compilerBanner = (& $iscc '/?' 2>&1 | Out-String)
if ($compilerBanner -notmatch '(?m)^Inno Setup 6 Command-Line Compiler') { throw 'This build requires Inno Setup 6.' }
# Every pronunciation lexicon the bundled Studio ships (lexicon.de.yaml, lexicon.en.yaml, ...).
$lexicons = Get-ChildItem '..\studio\src\learnontheroad_studio\lexicon.*.yaml' |
    ForEach-Object { '--add-data', "$($_.FullName);learnontheroad_studio" }
if (-not ($lexicons -match 'lexicon\.de\.yaml')) { throw 'German lexicon missing' }
# The bootloader splash shows before Python starts; the CLI cannot set its status-text options, so patch the spec.
Remove-Item 'LearnOnTheRoad-Studio.spec' -ErrorAction SilentlyContinue
Invoke-Checked uv (@(
    'run', 'pyi-makespec', '--specpath', '.', '--onedir', '--console', '--splash', 'assets\splash.png',
    '--hide-console', 'hide-early', '--name', 'LearnOnTheRoad-Studio',
    '--icon', 'assets\learnontheroad.ico',
    '--paths', 'src', '--paths', '..\studio\src',
    '--collect-all', 'webview', '--collect-all', 'copilot',
    '--collect-all', 'sherpa_onnx', '--collect-all', 'onnxruntime',
    '--collect-all', 'espeakng_loader', '--collect-all', 'language_tags',
    '--collect-all', 'keyring', '--hidden-import', 'keyring.backends.Windows',
    '--copy-metadata', 'lameenc', '--copy-metadata', 'pillow',
    '--copy-metadata', 'numpy', '--copy-metadata', 'cryptography',
    '--copy-metadata', 'phonemizer-fork',
    '--add-data', 'src\learnontheroad_desktop\web;learnontheroad_desktop\web',
    '--add-data', '..\core\designsystem\src\main\res\font;learnontheroad_desktop\fonts',
    'src\learnontheroad_desktop\app.py'
) + $lexicons)
$spec = Get-Content -Raw 'LearnOnTheRoad-Studio.spec'
$splashDefaults = '(?s)text_pos=None,\s*text_size=12,\s*minify_script=True,\s*always_on_top=True,'
if ($spec -notmatch $splashDefaults) { throw 'PyInstaller spec has no default Splash text options to configure' }
# Status line left-aligned with the accent bar (PyInstaller anchors it bottom-left). PyInstaller inserts the font family
# into Tcl unquoted, hence the braces. Not always-on-top, so users can switch windows while Studio starts.
$spec = $spec -replace $splashDefaults, (
    "text_pos=(200, 308),`n    text_size=-14,`n    text_font='{Segoe UI}',`n    text_color='#A4A7B5',`n" +
    "    minify_script=True,`n    always_on_top=False,")
Set-Content 'LearnOnTheRoad-Studio.spec' $spec -Encoding utf8NoBOM
Invoke-Checked uv @('run', 'pyinstaller', '--noconfirm', '--clean', 'LearnOnTheRoad-Studio.spec')
Copy-Item 'assets\LearnOnTheRoad-Studio.exe.config' 'dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe.config'
& '..\tools\windows\sign-executable.ps1' -Path 'dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe'
Invoke-Checked '.\dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe' @('--selfcheck')
Invoke-Checked '.\dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe' @('--smoke')
Copy-Item '..\docs\desktop.md' 'dist\LearnOnTheRoad-Studio\README.md'
Copy-Item 'THIRD-PARTY-NOTICES.md', 'FONT-LICENSE-OFL.txt' 'dist\LearnOnTheRoad-Studio'
$bundle = (Resolve-Path 'dist\LearnOnTheRoad-Studio').Path
$inventory = @(Get-ChildItem -LiteralPath $bundle -Recurse -File |
    ForEach-Object { $_.FullName.Substring($bundle.Length + 1).Replace('\', '/') } |
    Where-Object { $_ -ne 'studio-install.json' } | Sort-Object)
@{version=$version; files=$inventory} | ConvertTo-Json -Depth 3 |
    Set-Content 'dist\LearnOnTheRoad-Studio\studio-install.json' -Encoding utf8NoBOM
Compress-Archive -Path 'dist\LearnOnTheRoad-Studio' -DestinationPath 'dist\LearnOnTheRoad-Studio-windows-x64.zip' -Force
$signed = -not [string]::IsNullOrWhiteSpace($env:WINDOWS_SIGNING_PFX_BASE64)
$isccArguments = @("/DAppVersion=$version")
if ($signed) {
    # Inno Setup signs both the setup and its embedded uninstaller; $q is a quote and $f the quoted file.
    # Reuse this PowerShell host: a child powershell.exe would inherit an incompatible pwsh PSModulePath.
    $shell = (Get-Process -Id $PID).Path
    $signer = (Resolve-Path '..\tools\windows\sign-executable.ps1').Path
    $isccArguments += '/DSignSetup', "/Slearnontheroad=`$q$shell`$q -NoProfile -ExecutionPolicy Bypass -File `$q$signer`$q -Path `$f"
}
Invoke-Checked $iscc ($isccArguments + 'installer.iss')
if ($signed) {
    & '..\tools\windows\assert-signed.ps1' -Path @(
        'dist\LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe', 'dist\LearnOnTheRoad-Studio-Setup-windows-x64.exe'
    )
}

# Release test: a browser-downloaded ZIP marks every extracted file with Mark-of-the-Web (ZoneId=3);
# pythonnet must still load Python.Runtime.dll from such a copy.
$motw = Join-Path ([IO.Path]::GetTempPath()) "learnontheroad-motw-$PID"
Remove-Item $motw -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive 'dist\LearnOnTheRoad-Studio-windows-x64.zip' $motw
try {
    Get-ChildItem $motw -Recurse -File | ForEach-Object {
        Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3"
    }
    $runtime = Get-ChildItem $motw -Recurse -Filter 'Python.Runtime.dll' | Select-Object -First 1
    if (-not $runtime -or -not (Get-Item -LiteralPath $runtime.FullName -Stream Zone.Identifier -ErrorAction SilentlyContinue)) {
        throw 'MOTW release test could not mark Python.Runtime.dll'
    }
    $smoke = & (Join-Path $motw 'LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe') --smoke
    if ($LASTEXITCODE -ne 0 -or -not ($smoke -match '"clr": true')) { throw "MOTW smoke failed: $smoke" }
    # Real hidden WinForms/EdgeChromium initialization, not just Python imports.
    Invoke-Checked (Join-Path $motw 'LearnOnTheRoad-Studio\LearnOnTheRoad-Studio.exe') @('--gui-smoke')
} finally {
    Remove-Item $motw -Recurse -Force -ErrorAction SilentlyContinue
}
Get-FileHash 'dist\LearnOnTheRoad-Studio-windows-x64.zip' -Algorithm SHA256
& '.\test-install.ps1' -RequireSignature:$signed
