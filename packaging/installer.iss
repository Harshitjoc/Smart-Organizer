; Smart Organizer - Inno Setup 6.3+ script.  ONE script, TWO outputs:
;   ISCC.exe /DAppVersion=2.2.0 packaging\installer.iss             -> dist\SmartOrganizer-Setup.exe           (normal installer)
;   ISCC.exe /DAppVersion=2.2.0 /DPORTABLE packaging\installer.iss  -> dist\SmartOrganizer-Portable-Setup.exe  (portable extractor)
#ifndef AppVersion
  #define AppVersion "2.2.0"
#endif
#define AppName "Smart Organizer"
#define AppExe  "SmartOrganizer.exe"
#ifdef PORTABLE
  #define OutName "SmartOrganizer-Portable-Setup"
  #define SrcDir  "..\dist\SmartOrganizer-Portable"
#else
  #define OutName "SmartOrganizer-Setup"
  #define SrcDir  "..\dist\SmartOrganizer"
#endif

[Setup]
AppId={{6B1F3A52-8C0D-4E57-9A41-5D2E7C0B91A3}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Smart Organizer
VersionInfoVersion={#AppVersion}
OutputDir=..\dist
OutputBaseFilename={#OutName}
SetupIconFile=assets\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
UsePreviousLanguage=no
ShowLanguageDialog=yes
#ifdef PORTABLE
; --- portable: just unpack into a folder (e.g. on a USB drive). Nothing is registered on this PC.
DefaultDirName={userdocs}\SmartOrganizer-Portable
PrivilegesRequired=lowest
Uninstallable=no
CreateUninstallRegKey=no
UsePreviousAppDir=no
#else
; --- normal install: per-user by default (no admin needed); the dialog lets an admin install for everyone.
DefaultDirName={autopf}\{#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=yes
#endif

[Languages]
Name: "english";             MessagesFile: "compiler:Default.isl"
Name: "spanish";             MessagesFile: "compiler:Languages\Spanish.isl"
Name: "french";              MessagesFile: "compiler:Languages\French.isl"
Name: "german";              MessagesFile: "compiler:Languages\German.isl"
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "russian";             MessagesFile: "compiler:Languages\Russian.isl"
Name: "japanese";            MessagesFile: "compiler:Languages\Japanese.isl"
Name: "turkish";             MessagesFile: "compiler:Languages\Turkish.isl"

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

#ifndef PORTABLE
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "contextmenu"; Description: "Add ""Organize with Smart Organizer"" to the folder right-click menu"; GroupDescription: "Integration (optional):"; Flags: unchecked
Name: "ollama";      Description: "Also install Ollama - free, private, offline AI for smart sorting (needs internet, optional)"; GroupDescription: "Optional extras:"; Flags: unchecked

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}";  Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SmartOrganizer"; ValueType: string; ValueName: ""; ValueData: "Organize with Smart Organizer"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SmartOrganizer\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" --gui-folder ""%1"""; Tasks: contextmenu

[Run]
; Setup step: prepare the data folder + default language, and verify the install works.
Filename: "{app}\{#AppExe}"; Parameters: "--postinstall --lang {code:AppLang}"; Flags: runhidden waituntilterminated; StatusMsg: "Setting up Smart Organizer..."
Filename: "{cmd}"; Parameters: "/C winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements"; Flags: runhidden waituntilterminated; StatusMsg: "Installing Ollama (optional)..."; Tasks: ollama
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
#else
[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
#endif

[Code]
#ifndef PORTABLE
function AppLang(Param: String): String;
begin
  { Languages the app already ships; others start in English and can be switched in the first-run wizard. }
  Result := 'en';
  if ActiveLanguage = 'spanish' then Result := 'es'
  else if ActiveLanguage = 'french' then Result := 'fr';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    DataDir := ExpandConstant('{%USERPROFILE}\.smart_organizer');
    if DirExists(DataDir) then
      if MsgBox('Also delete your Smart Organizer history, settings and App Trash?' + #13#10 + #13#10 +
                'Choose NO to keep them (recommended - this is your undo history).',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
#endif
