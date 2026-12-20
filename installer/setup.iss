; Inno Setup 6 installer script for iMirror Studio (Windows 10 / 11 x64)
; Build first with installer\build_windows.ps1, then compile with ISCC.exe.

#define MyAppName "iMirror Studio"
#define MyAppVersion "0.1.0"
#define MyAppExeName "iMirrorStudio.exe"

[Setup]
AppId={{8D4F61C2-3D28-4A51-9B17-E6C2A7385109}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=dist
OutputBaseFilename=iMirrorStudio-Setup-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "firewall"; Description: "Allow iMirror Studio on Private networks (mDNS UDP 5353 & AirPlay TCP 7000)"; GroupDescription: "Network Access:"; Flags: unchecked

[Files]
Source: "..\dist\iMirrorStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""iMirror Studio (AirPlay RTSP)"" dir=in action=allow protocol=TCP localport=7000 profile=private"; Flags: runhidden; Tasks: firewall
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""iMirror Studio (mDNS)"" dir=in action=allow protocol=UDP localport=5353 profile=private"; Flags: runhidden; Tasks: firewall
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""iMirror Studio (AirPlay RTSP)"""; Flags: runhidden; RunOnceId: "RemoveRTSPRule"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""iMirror Studio (mDNS)"""; Flags: runhidden; RunOnceId: "RemoveMDNSRule"
