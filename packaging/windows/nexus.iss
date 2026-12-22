; Instalador do NEXUS. Gerado por build.ps1, que passa a versão com /DVersion.
#ifndef Version
  #define Version "1.5.1"
#endif

[Setup]
AppId={{6B0D4B52-3E0A-4F0B-9C1B-1B7F3B9C5E21}
AppName=NEXUS
AppVersion={#Version}
AppPublisher=asafedev-br
AppPublisherURL=https://github.com/asafedev-br/nexus
DefaultDirName={autopf}\NEXUS
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
SetupIconFile=nexus.ico
CloseApplications=yes
AppMutex=NexusMonitorApp
OutputDir=..\..\dist
OutputBaseFilename=NEXUS-{#Version}-instalador
UninstallDisplayIcon={app}\NEXUS.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "br"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\..\build\onedir\NEXUS\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\NEXUS"; Filename: "{app}\NEXUS.exe"
Name: "{autodesktop}\NEXUS"; Filename: "{app}\NEXUS.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NEXUS.exe"; Description: "{cm:LaunchProgram,NEXUS}"; Flags: nowait postinstall skipifsilent
; Atualização pedida pelo painel: instala em silêncio e reabre.
Filename: "{app}\NEXUS.exe"; Flags: nowait; Check: DeveReabrir

[Code]
function DeveReabrir: Boolean;
begin
  Result := ExpandConstant('{param:REINICIAR|0}') = '1';
end;
