[Setup]
AppName=Pacecrest
AppVersion=0.20.0
AppPublisher=Devansh Patel
VersionInfoVersion=0.20.0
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

{ Saved tasks, clipboard library and settings live outside the program folder. Ask before
  removing them. A silent uninstall keeps them. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  Local: String;
begin
  if CurUninstallStep = usUninstall then
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Pacecrest.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    if MsgBox('Also delete your Pacecrest data (tasks, notes, saved clips, calendar link and settings)?' + #13#10 + #13#10 +
        'This cannot be undone. Choose No to keep it for a later install.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      Local := ExpandConstant('{localappdata}');
      DelTree(Local + '\Pacecrest', True, True, True);
      DelTree(Local + '\Vela', True, True, True);
      DelTree(Local + '\python\Vela', True, True, True);
      DelTree(Local + '\pythonw\Vela', True, True, True);
      RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Pacecrest');
      RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Vela');
    end;
  end;
end;
