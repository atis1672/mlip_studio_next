; Inno Setup script for the Windows installer of MLIP Workbench and MLIP Active Learning Studio
; (two programs, one folder, one shared set of model engines).
; Build:  iscc /DMyAppVersion=<version> packaging\windows\MLIPStudioNext.iss   (after PyInstaller)
; Per-user install (no administrator rights). The model engines (PyTorch, MACE, ...) are
; installed afterwards by installer\install.ps1 from the last wizard page / Start menu.

#define MyAppName "MLIP Active Learning Studio"
#define MyWbName "MLIP Workbench"
#ifndef MyAppVersion
  #define MyAppVersion "2.4.0"
#endif
#define MyAppExe "MLIP Workbench.exe"
#define MyAlExe "MLIP Active Learning Studio.exe"
#define MyAppUrl "https://github.com/atis1672/mlip_studio_next"
#define PS "powershell.exe"
#define PSArgs "-NoProfile -ExecutionPolicy Bypass -File"

[Setup]
AppId={{6C1F2E54-7B0A-4D7E-9F1B-3A5D8E2C4B90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Serdar Önen
AppPublisherURL={#MyAppUrl}
AppSupportURL={#MyAppUrl}/issues
AppUpdatesURL={#MyAppUrl}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist_installer
OutputBaseFilename=MLIP_Studio_Next_Setup_{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExe}
VersionInfoVersion={#MyAppVersion}
CloseApplications=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
turkish.Engines=Model motorlarını kur veya onar
english.Engines=Install or repair model engines
turkish.RemoveEngines=Model motorlarını kaldır
english.RemoveEngines=Remove model engines
turkish.Console=MLIP Workbench (konsol)
english.Console=MLIP Workbench (console)
turkish.AlConsole=MLIP Active Learning Studio (konsol)
english.AlConsole=MLIP Active Learning Studio (console)
turkish.AlDesktopIcon=Masaüstüne Active Learning Studio kısayolu ekle
english.AlDesktopIcon=Create a desktop shortcut for Active Learning Studio
turkish.DesktopIcon=Masaüstüne kısayol ekle
english.DesktopIcon=Create a desktop shortcut
turkish.StartDesktopIcon=Masaüstüne başlangıç ekranı kısayolu ekle (MLIP Start)
english.StartDesktopIcon=Create a desktop shortcut for the start screen (MLIP Start)
turkish.RunEngines=Model motorlarını şimdi kur (yaklaşık 6-8 GB indirir, 15-45 dk)
english.RunEngines=Install the model engines now (downloads about 6-8 GB, 15-45 min)

[Tasks]
Name: "startdesktopicon"; Description: "{cm:StartDesktopIcon}"
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked
Name: "aldesktopicon"; Description: "{cm:AlDesktopIcon}"; Flags: unchecked

[InstallDelete]
; Files and shortcuts of the previous program name (MLIP Studio Next) are removed when updating.
Type: files; Name: "{app}\MLIP Studio Next.exe"
Type: files; Name: "{app}\MLIP Studio Next (console).exe"
Type: files; Name: "{autodesktop}\MLIP Studio Next.lnk"
Type: filesandordirs; Name: "{autoprograms}\MLIP Studio Next"
; The physics laboratories moved to Physics Campus (stage 53): their programs, notes and shortcuts of 2.3.0 go when updating.
Type: files; Name: "{app}\Particle Lab.exe"
Type: files; Name: "{app}\Particle Lab (console).exe"
Type: files; Name: "{app}\Optics Lab.exe"
Type: files; Name: "{app}\Optics Lab (console).exe"
Type: files; Name: "{app}\_internal\PARTICLE_LAB.md"
Type: files; Name: "{app}\_internal\OPTICS_LAB.md"
Type: files; Name: "{group}\Particle Lab.lnk"
Type: files; Name: "{group}\Optics Lab.lnk"
Type: files; Name: "{group}\Particle Lab (konsol).lnk"
Type: files; Name: "{group}\Particle Lab (console).lnk"
Type: files; Name: "{group}\Optics Lab (konsol).lnk"
Type: files; Name: "{group}\Optics Lab (console).lnk"

[Files]
Source: "..\..\dist\MLIPStudioNext\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\..\installer\*"; DestDir: "{app}\installer"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\THIRD_PARTY_LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\MLIP Start"; Filename: "{app}\{#MyAppExe}"; Parameters: "--start"
Name: "{group}\{#MyWbName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{cm:Console}"; Filename: "{app}\MLIP Workbench (console).exe"
Name: "{group}\MLIP Active Learning Studio"; Filename: "{app}\{#MyAlExe}"
Name: "{group}\{cm:AlConsole}"; Filename: "{app}\MLIP Active Learning Studio (console).exe"
Name: "{group}\{cm:Engines}"; Filename: "{#PS}"; Parameters: "{#PSArgs} ""{app}\installer\install.ps1"" -SkipGui -NoShortcuts"; WorkingDir: "{app}"
Name: "{group}\{cm:RemoveEngines}"; Filename: "{#PS}"; Parameters: "{#PSArgs} ""{app}\installer\uninstall.ps1"" -EnginesOnly"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\MLIP Start"; Filename: "{app}\{#MyAppExe}"; Parameters: "--start"; Tasks: startdesktopicon
Name: "{autodesktop}\{#MyWbName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon
Name: "{autodesktop}\MLIP Active Learning Studio"; Filename: "{app}\{#MyAlExe}"; Tasks: aldesktopicon

[Run]
Filename: "{#PS}"; Parameters: "{#PSArgs} ""{app}\installer\install.ps1"" -SkipGui -NoShortcuts"; WorkingDir: "{app}"; Description: "{cm:RunEngines}"; Flags: postinstall skipifsilent
Filename: "{app}\{#MyAppExe}"; Parameters: "--start"; Description: "MLIP Start"; Flags: postinstall nowait skipifsilent unchecked
; Update from inside the program (stage 9): the program runs this installer with /SILENT /MLIPRESTART=wb (or al) and
; closes itself; the program that asked is started again.
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: RestartAfterUpdate('wb')
Filename: "{app}\{#MyAlExe}"; Flags: nowait; Check: RestartAfterUpdate('al')

[Code]
function RestartAfterUpdate(Which: String): Boolean;
begin
  Result := CompareText(ExpandConstant('{param:MLIPRESTART|}'), Which) = 0;
end;
