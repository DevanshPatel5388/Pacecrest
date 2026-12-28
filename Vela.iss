[Setup]
AppName=Vela
AppVersion=0.6.1
DefaultDirName={localappdata}\Programs\Vela
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Vela-Setup
SetupIconFile=Vela.ico
UninstallDisplayIcon={app}\Vela.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "dist\Vela\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Vela"; Filename: "{app}\Vela.exe"
