[Setup]
AppName=Lumi
AppVersion=1.6
AppVerName=Lumi by vscosoul
AppPublisher=vscosoul
AppCopyright=Lumi by vscosoul
LicenseFile=LICENSE.txt
DefaultDirName={autopf}\Lumi
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=instalator
OutputBaseFilename=LumiSetup
SetupIconFile=lumi.ico
UninstallDisplayIcon={app}\Lumi.exe
CloseApplications=yes

[Tasks]
Name: "autostart"; Description: "Start Lumi with Windows"

[Files]
Source: "dist\Lumi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion; Excludes: "log.txt,client_id.txt,.spotify_token,settings.json,voice_*.mp3"

[InstallDelete]
Type: files; Name: "{userdesktop}\Lumi.lnk"
Type: files; Name: "{userstartup}\W_TLE*.lnk"
Type: files; Name: "{userstartup}\Lumi*.lnk"

[Icons]
Name: "{autoprograms}\Lumi"; Filename: "{app}\Lumi.exe"
Name: "{autodesktop}\Lumi"; Filename: "{app}\Lumi.exe"; IconFilename: "{app}\Lumi.exe"
Name: "{autostartup}\Lumi"; Filename: "{app}\Lumi.exe"; Tasks: autostart

[Run]
Filename: "{app}\Lumi.exe"; Description: "Start Lumi"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
// zamyka dzialajaca Lumi przed aktualizacja
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im Lumi.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
