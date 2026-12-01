; Instalador do YT Downloader (Inno Setup 6)
; Compilar: iscc /DMyAppVersion=1.0.0 installer\YTDownloader.iss
; Espera o build do PyInstaller em dist\YTDownloader\

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "YT Downloader"
#define MyAppExe "YTDownloader.exe"
#define MyAppPublisher "Daniel Nunes"
#define MyAppURL "https://github.com/NunesDanielPT/YTdownloader"

[Setup]
; Não mudar o AppId: o ShowKit deteta a app pela chave {AppId}_is1
AppId={{8C0C90F5-A46B-4417-8104-2BD3153E2582}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
; Instala por utilizador, sem pedir administrador (o ShowKit instala em silêncio)
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\YTDownloader
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=..\release
OutputBaseFilename=YTDownloader-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\YTDownloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; atualização feita pela própria app (/RELAUNCH=1): volta a abri-la no fim
Filename: "{app}\{#MyAppExe}"; Flags: nowait runasoriginaluser; Check: ShouldRelaunch

[Code]
function ShouldRelaunch(): Boolean;
begin
  Result := WizardSilent() and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

[UninstallDelete]
; ferramentas descarregadas pela app (yt-dlp, Deno, FFmpeg) e definições
Type: filesandordirs; Name: "{localappdata}\YTDownloader"
