#ifndef AppVersion
  #error AppVersion must be supplied by build.ps1
#endif
#ifndef AppArch
  #define AppArch "x64"
#endif
#if AppArch == "x64"
  #define ArchAllowed "x64os"
  #define AppMinVersion "10.0.14393"
  #define NetRelease "394802"
  #define NetVersion "4.6.2"
#elif AppArch == "arm64"
  ; Native ARM64 .NET Framework (4.8.1) exists only on Windows 11; Studio's ARM64 build hosts it directly.
  #define ArchAllowed "arm64"
  #define AppMinVersion "10.0.22000"
  #define NetRelease "533320"
  #define NetVersion "4.8.1"
#else
  #error AppArch must be x64 or arm64
#endif

[Setup]
AppId={{69A24659-EC80-4541-8EAE-D2743FB04339}
AppName=LearnOnTheRoad Studio
AppVersion={#AppVersion}
AppPublisher=LearnOnTheRoad
AppPublisherURL=https://github.com/harrybin/LearnOnTheRoad
DefaultDirName={localappdata}\Programs\LearnOnTheRoad Studio
DefaultGroupName=LearnOnTheRoad Studio
PrivilegesRequired=lowest
ArchitecturesAllowed={#ArchAllowed}
ArchitecturesInstallIn64BitMode={#ArchAllowed}
MinVersion={#AppMinVersion}
OutputDir=dist
OutputBaseFilename=LearnOnTheRoad-Studio-Setup-{#AppVersion}-windows-{#AppArch}
SetupIconFile=assets\learnontheroad.ico
UninstallDisplayIcon={app}\LearnOnTheRoad-Studio.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
CloseApplications=no
CloseApplicationsFilter=LearnOnTheRoad-Studio.exe
RestartApplications=no
Uninstallable=not IsStaging
CreateUninstallRegKey=not IsStaging and not IsIsolatedTest
SetupLogging=yes
#ifdef SignSetup
; build.ps1 defines the "learnontheroad" sign tool (/S) only when a signing certificate is configured.
SignTool=learnontheroad
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.WebViewMissing=Microsoft Edge WebView2 Evergreen Runtime is required. Install it from Microsoft's WebView2 download page, then run Studio setup again. Python is included; no separate Python installation is needed.
de.WebViewMissing=Microsoft Edge WebView2 Evergreen Runtime wird benötigt. Bitte von Microsofts WebView2-Downloadseite installieren und Studio-Setup erneut starten. Python ist enthalten; eine separate Python-Installation ist nicht nötig.
en.NetMissing=Microsoft .NET Framework {#NetVersion} or newer is required. Update Windows, then run Studio setup again.
de.NetMissing=Microsoft .NET Framework {#NetVersion} oder neuer wird benötigt. Bitte Windows aktualisieren und Studio-Setup erneut starten.
en.OpenDownload=Open Microsoft's WebView2 download page now?
de.OpenDownload=Microsofts WebView2-Downloadseite jetzt öffnen?
en.Launch=Start LearnOnTheRoad Studio
de.Launch=LearnOnTheRoad Studio starten
en.ActiveJob=Studio is running. Close it after production finishes, then retry setup. Setup will not stop a production job.
de.ActiveJob=Studio läuft. Bitte nach Abschluss der Produktion schließen und Setup erneut versuchen. Setup beendet keine Produktion.

[Files]
Source: "dist\LearnOnTheRoad-Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\LearnOnTheRoad Studio"; Filename: "{app}\LearnOnTheRoad-Studio.exe"; Check: not IsStaging and not IsIsolatedTest

[Run]
Filename: "{app}\LearnOnTheRoad-Studio.exe"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent; Check: not IsStaging

[Code]
function IsStaging: Boolean;
var
  Index: Integer;
begin
  Result := False;
  for Index := 1 to ParamCount do
    if CompareText(ParamStr(Index), '/STAGEONLY') = 0 then
      Result := True;
end;

function IsIsolatedTest: Boolean;
var
  Index: Integer;
begin
  Result := False;
  for Index := 1 to ParamCount do
    if CompareText(ParamStr(Index), '/ISOLATEDTEST') = 0 then
      Result := True;
end;

function RuntimeInstalled: Boolean;
var
  Version: String;
  Client: String;
begin
  Client := 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := (RegQueryStringValue(HKCU, Client, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM32, Client, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM64, Client, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function InitializeSetup: Boolean;
var
  Release: Cardinal;
  ErrorCode: Integer;
begin
  Result := False;
  if not RegQueryDWordValue({#AppArch == "x64" ? "HKLM32" : "HKLM64"}, 'Software\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release) or
      (Release < {#NetRelease}) then begin
    SuppressibleMsgBox(CustomMessage('NetMissing'), mbError, MB_OK, IDOK);
    exit;
  end;
  if not RuntimeInstalled then begin
    SuppressibleMsgBox(CustomMessage('WebViewMissing'), mbError, MB_OK, IDOK);
    if not WizardSilent then
      if MsgBox(CustomMessage('OpenDownload'), mbConfirmation, MB_YESNO) = IDYES then
        ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    exit;
  end;
  Result := True;
end;

function InstallationRunning: Boolean;
var
  Locator, Services, Processes, Process: Variant;
  Index: Integer;
begin
  Result := True;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Services := Locator.ConnectServer('', 'root\CIMV2');
    Processes := Services.ExecQuery('SELECT ExecutablePath FROM Win32_Process WHERE Name = "LearnOnTheRoad-Studio.exe"');
    for Index := 0 to Processes.Count - 1 do begin
      Process := Processes.ItemIndex(Index);
      if not VarIsNull(Process.ExecutablePath) then
        if CompareText(Process.ExecutablePath, ExpandConstant('{app}\LearnOnTheRoad-Studio.exe')) = 0 then
          exit;
    end;
    Result := False;
  except
    // Fail closed rather than replacing files when process detection is unavailable.
    Log('Cannot check running Studio processes: ' + GetExceptionMessage);
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := not InstallationRunning;
  if not Result then SuppressibleMsgBox(CustomMessage('ActiveJob'), mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not IsStaging and InstallationRunning then
    Result := CustomMessage('ActiveJob');
end;
