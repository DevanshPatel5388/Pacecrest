[Setup]
AppName=Pacecrest
AppVersion=0.7.0
DefaultDirName={localappdata}\Programs\Pacecrest
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Pacecrest-Setup
SetupIconFile=assets\Pacecrest.ico
UninstallDisplayIcon={app}\Pacecrest.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "dist\Pacecrest\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Pacecrest"; Filename: "{app}\Pacecrest.exe"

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
