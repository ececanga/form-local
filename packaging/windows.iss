#define AppVersion "0.4.0b2"
[Setup]
AppId=FormLocal.Desktop
AppName=FormLocal
AppVersion={#AppVersion}
VersionInfoVersion=0.4.0.1
AppPublisher=Ece Canga
AppPublisherURL=https://github.com/ececanga/form-local
DefaultDirName={localappdata}\Programs\FormLocal
DefaultGroupName=FormLocal
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FormLocal-{#AppVersion}-Windows-x64-unsigned-testing
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\FormLocal.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
[Files]
Source: "..\dist\FormLocal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\FormLocal"; Filename: "{app}\FormLocal.exe"
Name: "{autodesktop}\FormLocal"; Filename: "{app}\FormLocal.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Run]
Filename: "{app}\FormLocal.exe"; Description: "Open FormLocal"; Flags: nowait postinstall skipifsilent
