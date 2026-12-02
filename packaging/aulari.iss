; Windows installer for Aulari (Inno Setup 6). Built in GitHub Actions from the
; PyInstaller folder dist\Aulari, so the user sees one application instead of
; Aulari.exe plus _internal (decided on 2026-12-02, design.md section 12).
;
; Per-user install, no administrator rights: %LOCALAPPDATA%\Programs\Aulari.
; Installing a newer version over an older one updates it; settings, session
; and registry live in %LOCALAPPDATA%\aulari and are kept.
;
; Build (version without the leading 'v'):
;   ISCC.exe /DAppVersion=0.7.0 packaging\aulari.iss

#ifndef AppVersion
  #error Pass the version: ISCC.exe /DAppVersion=x.y.z packaging\aulari.iss
#endif

[Setup]
; Never change AppId: Windows uses it to recognise updates and the uninstaller.
AppId={{EC6258E7-A87F-4214-9BBA-B89DACE314BF}
AppName=Aulari
AppVersion={#AppVersion}
AppVerName=Aulari {#AppVersion}
AppPublisher=ALar89
AppPublisherURL=https://github.com/ALar89/aulari
AppSupportURL=https://github.com/ALar89/aulari/issues
AppUpdatesURL=https://github.com/ALar89/aulari/releases
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Aulari
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=Aulari
OutputDir=..\dist
OutputBaseFilename=Aulari-Setup-v{#AppVersion}
SetupIconFile=..\src\aulari\assets\aulari.ico
UninstallDisplayIcon={app}\Aulari.exe
UninstallDisplayName=Aulari
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Close a running Aulari before replacing its files.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "ca"; MessagesFile: "compiler:Languages\Catalan.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Files of the previous version that the new one may no longer have.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Aulari\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Aulari"; Filename: "{app}\Aulari.exe"
Name: "{userdesktop}\Aulari"; Filename: "{app}\Aulari.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Aulari.exe"; Description: "{cm:LaunchProgram,Aulari}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; The automatic sync task (D7) would point to a removed program.
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Aulari\Sync"" /F"; Flags: runhidden; RunOnceId: "DeleteSyncTask"
