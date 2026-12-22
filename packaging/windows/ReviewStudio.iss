#define AppName "Auto Review Studio"
#define AppVersion "7.39"
[Setup]
AppId=ReviewStudioLocal
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\ReviewStudio
DefaultGroupName=Review Studio
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=ReviewStudio_7_39_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
Uninstallable=yes
[Files]
Source: "stage\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Review Studio"; Filename: "{app}\ReviewStudio.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Review Studio"; Filename: "{app}\ReviewStudio.exe"; WorkingDir: "{app}"
[Run]
Filename: "{app}\ReviewStudio.exe"; Description: "Mo Review Studio (lan dau can cai thu vien)"; Flags: nowait postinstall skipifsilent unchecked
