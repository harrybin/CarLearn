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
# Every pronunciation lexicon the bundled Studio ships (lexicon.de.yaml, lexicon.en.yaml, ...).
$lexicons = Get-ChildItem '..\studio\src\carlearn_studio\lexicon.*.yaml' |
    ForEach-Object { '--add-data', "$($_.FullName);carlearn_studio" }
if (-not ($lexicons -match 'lexicon\.de\.yaml')) { throw 'German lexicon missing' }
Invoke-Checked uv (@(
    'run', 'pyinstaller', '--noconfirm', '--clean', '--onedir', '--console',
    '--hide-console', 'hide-early', '--name', 'CarLearn-Studio',
    '--icon', 'assets\carlearn.ico',
    '--paths', 'src', '--paths', '..\studio\src',
    '--collect-all', 'webview', '--collect-all', 'copilot',
    '--collect-all', 'sherpa_onnx', '--collect-all', 'onnxruntime',
    '--collect-all', 'espeakng_loader', '--collect-all', 'language_tags',
    '--collect-all', 'keyring', '--hidden-import', 'keyring.backends.Windows',
    '--copy-metadata', 'lameenc', '--copy-metadata', 'pillow',
    '--copy-metadata', 'numpy', '--copy-metadata', 'cryptography',
    '--copy-metadata', 'phonemizer-fork',
    '--add-data', 'src\carlearn_desktop\web;carlearn_desktop\web',
    '--add-data', '..\core\designsystem\src\main\res\font;carlearn_desktop\fonts',
    'src\carlearn_desktop\app.py'
) + $lexicons)
Invoke-Checked '.\dist\CarLearn-Studio\CarLearn-Studio.exe' @('--selfcheck')
Invoke-Checked '.\dist\CarLearn-Studio\CarLearn-Studio.exe' @('--smoke')
Copy-Item '..\docs\desktop.md' 'dist\CarLearn-Studio\README.md'
Copy-Item 'THIRD-PARTY-NOTICES.md', 'FONT-LICENSE-OFL.txt' 'dist\CarLearn-Studio'
Compress-Archive -Path 'dist\CarLearn-Studio' -DestinationPath 'dist\CarLearn-Studio-windows-x64.zip' -Force
Get-FileHash 'dist\CarLearn-Studio-windows-x64.zip' -Algorithm SHA256
