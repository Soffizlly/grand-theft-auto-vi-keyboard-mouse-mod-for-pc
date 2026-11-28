#define AppSlug "GTA-Chiaki-Controls"
#define AppName "GTA Chiaki Controls"
#define AppExe AppSlug + ".exe"
#define AppRepo "https://github.com/Soffizlly/grand-theft-auto-vi-keyboard-mouse-mod-for-pc"
#define ChiakiReleases "https://github.com/chiaki-ng/chiaki-ng/releases/latest"
#define DriverExe "ViGEmBus-1.22.0.exe"

[Setup]
AppId={{73198714-AFE8-4E6F-8FAE-D7B0FD9BE205}
AppName={#AppName}
AppVersion={#AppVersion}
VersionInfoVersion={#FileVersion}
VersionInfoProductName={#AppName}
VersionInfoCompany=@Soffizlly
AppPublisher=@Soffizlly
AppPublisherURL={#AppRepo}
AppSupportURL={#AppRepo}/blob/main/README.md
AppUpdatesURL={#AppRepo}/releases/latest
DefaultDirName={localappdata}\Programs\{#AppSlug}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
UninstallDisplayIcon={app}\{#AppExe}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
AlwaysRestart=no
RestartIfNeededByRun=no
CloseApplications=no
RestartApplications=no
ShowLanguageDialog=yes
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputBaseFilename={#SetupName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
english.InstallDriver=Install the ViGEmBus driver (administrator approval required)
spanish.InstallDriver=Instalar el controlador ViGEmBus (requiere permisos de administrador)
russian.InstallDriver=Установить драйвер ViGEmBus (требуются права администратора)
english.GetChiaki=Download chiaki-ng (installed separately)
spanish.GetChiaki=Descargar chiaki-ng (se instala por separado)
russian.GetChiaki=Скачать chiaki-ng (устанавливается отдельно)
english.LaunchProfile=Open GTA Chiaki Controls
spanish.LaunchProfile=Abrir GTA Chiaki Controls
russian.LaunchProfile=Открыть GTA Chiaki Controls

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE-ViGEmBus.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#DriverPath}"; DestDir: "{tmp}"; DestName: "{#DriverExe}"; Flags: deleteafterinstall; Check: NeedsViGEmBus

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"

[Run]
Filename: "{tmp}\{#DriverExe}"; Parameters: "/norestart"; Description: "{cm:InstallDriver}"; Verb: "runas"; Flags: postinstall unchecked skipifsilent shellexec waituntilterminated; Check: NeedsViGEmBus
Filename: "{#ChiakiReleases}"; Description: "{cm:GetChiaki}"; Flags: postinstall unchecked skipifsilent shellexec
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:LaunchProfile}"; Flags: postinstall skipifsilent nowait

[Code]
function NeedsViGEmBus: Boolean;
begin
  Result := not WizardSilent
    and not RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\ViGEmBus');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  SettingsDir, LanguageFile, SeedFile: String;
  LanguageCode: AnsiString;
begin
  if (CurStep <> ssPostInstall) or WizardSilent then
    Exit;

  SettingsDir := ExpandConstant('{localappdata}\{#AppSlug}');
  LanguageFile := AddBackslash(SettingsDir) + 'language.txt';
  if FileExists(LanguageFile) then
    Exit;

  if ActiveLanguage = 'spanish' then
    LanguageCode := 'es'
  else if ActiveLanguage = 'russian' then
    LanguageCode := 'ru'
  else
    LanguageCode := 'en';

  SeedFile := ExpandConstant('{tmp}\profile-language.txt');
  if not ForceDirectories(SettingsDir) or not SaveStringToFile(SeedFile, LanguageCode, False) then
  begin
    Log('Could not prepare the profile language.');
    Exit;
  end;

  { Preserve a choice saved by the app even if it changed during Setup. }
  if not CopyFile(SeedFile, LanguageFile, True) and not FileExists(LanguageFile) then
    Log('Could not save the initial profile language.');
end;
