# Install a stand-in for the old Vela, then the new setup, and check that the change is clean.
# For the build server only.
$ErrorActionPreference = 'Stop'
$programs = "$env:LOCALAPPDATA\Programs"
$menu = [Environment]::GetFolderPath('Programs')
New-Item -ItemType Directory -Force old\files | Out-Null
Copy-Item "$env:SystemRoot\System32\ping.exe" old\files\Vela.exe
@'
[Setup]
AppName=Vela
AppVersion=0.6.1
DefaultDirName={localappdata}\Programs\Vela
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=Old-Setup
[Files]
Source: "files\Vela.exe"; DestDir: "{app}"
[Icons]
Name: "{userprograms}\Vela"; Filename: "{app}\Vela.exe"
'@ | Set-Content old\old.iss
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /Q old\old.iss
$quiet = '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'
Start-Process old\Old-Setup.exe $quiet -Wait
if (-not (Test-Path "$programs\Vela\Vela.exe")) { throw 'The stand-in was not installed' }
Start-Process "$programs\Vela\Vela.exe" '-n 300 127.0.0.1' -WindowStyle Hidden
Start-Process dist\Pacecrest-Setup.exe $quiet -Wait
Start-Sleep 3
if (Test-Path "$programs\Vela\Vela.exe") { throw 'Old Vela is still there' }
if (Test-Path "$menu\Vela.lnk") { throw 'Old shortcut is still there' }
if (-not (Test-Path "$programs\Pacecrest\Pacecrest.exe")) { throw 'Pacecrest is missing' }
if (-not (Test-Path "$menu\Pacecrest.lnk")) { throw 'Pacecrest shortcut is missing' }
'ok   setup replaces the old Vela'
foreach ($file in 'THIRD-PARTY-NOTICES.md', 'licenses\LGPL-3.0.txt', 'licenses\Python.txt') {
    if (-not (Test-Path "$programs\Pacecrest\$file")) { throw "Missing $file" }
}
'ok   license notices are installed'

# A silent uninstall removes the program and keeps the saved data.
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Pacecrest" | Out-Null
Set-Content "$env:LOCALAPPDATA\Pacecrest\keep.txt" 'saved'
Start-Process "$programs\Pacecrest\unins000.exe" $quiet -Wait
Start-Sleep 5
if (Test-Path "$programs\Pacecrest\Pacecrest.exe") { throw 'Pacecrest was not removed' }
if (-not (Test-Path "$env:LOCALAPPDATA\Pacecrest\keep.txt")) { throw 'Saved data was deleted' }
'ok   silent uninstall keeps saved data'
