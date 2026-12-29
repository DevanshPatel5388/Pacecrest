[Setup]
AppName=Pacecrest
AppVersion=0.7.3
AppPublisher=Devansh Patel
VersionInfoVersion=0.7.3
VersionInfoDescription=Pacecrest Setup
ArchitecturesAllowed=x64compatible
MinVersion=10.0
CloseApplications=yes
DefaultDirName={localappdata}\Programs\Pacecrest
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Pacecrest-Setup
SetupIconFile=assets\Pacecrest.ico
UninstallDisplayIcon={app}\Pacecrest.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "dist\Pacecrest\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Pacecrest"; Filename: "{app}\Pacecrest.exe"
Name: "{userdesktop}\Pacecrest"; Filename: "{app}\Pacecrest.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Pacecrest.exe"; Description: "Start Pacecrest"; Flags: nowait postinstall skipifsilent

[Registry]
; The app itself turns "Start with Windows" on. Uninstalling removes it.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Pacecrest"; Flags: uninsdeletevalue dontcreatekey

[Code]
{ The app was called Vela until 0.6.1. Remove that program; its saved data stays. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Command: String;
  Code: Integer;
begin
  if (CurStep = ssInstall) and RegQueryStringValue(HKCU,
      'Software\Microsoft\Windows\CurrentVersion\Uninstall\Vela_is1', 'UninstallString', Command) then
  begin
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Vela.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Exec(RemoveQuotes(Command), '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;
