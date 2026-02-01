; Business Manager - Script d'installation Inno Setup
; ===================================================

#define MyAppName "Business Manager"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Votre Société"
#define MyAppURL "https://votresite.com"
#define MyAppExeName "main.exe"
#define MyAppAssocName MyAppName + " Database"
#define MyAppAssocExt ".db"
#define MyAppAssocKey StringChange(MyAppAssocName, " ", "") + MyAppAssocExt

[Setup]
; NOTE: The value of AppId uniquely identifies this application.
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=license.txt  ; Créez ce fichier
; Uncomment the following line to run in non administrative install mode (install for current user only.)
;PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=.\Output
OutputBaseFilename=BusinessManager_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=icon.ico  ; Ajoutez une icône 64x64

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; OnlyBelowVersion: 6.1; Check: not IsAdminInstallMode

[Files]
; Fichier exécutable principal
Source: "dist\main.exe"; DestDir: "{app}"; Flags: ignoreversion

; Dossiers nécessaires
Source: "backups\*"; DestDir: "{app}\backups"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "restore\*"; DestDir: "{app}\restore"; Flags: ignoreversion recursesubdirs createallsubdirs

; Fichiers de configuration et templates
Source: "credentials_template.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "README_GoogleDrive.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion

; NOTE: Don't use "Flags: ignoreversion" on any shared system files

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:ProgramOnTheWeb,{#MyAppName}}"; Filename: "{#MyAppURL}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunchicon

[Registry]
; Associer les fichiers .db à votre application
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocExt}"; ValueType: string; ValueName: ""; ValueData: "{#MyAppAssocKey}"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocKey}"; ValueType: string; ValueName: ""; ValueData: "{#MyAppAssocName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocKey}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocKey}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".db"; ValueData: ""

[Run]
; Lancer l'application après installation
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

; Ouvrir le guide Google Drive
Filename: "{app}\README_GoogleDrive.txt"; Description: "Ouvrir le guide Google Drive"; Flags: postinstall shellexec skipifsilent unchecked

[UninstallRun]
; Nettoyer les fichiers temporaires
Filename: "{cmd}"; Parameters: "/C rmdir /s /q ""{app}\backups"""; Flags: runhidden
Filename: "{cmd}"; Parameters: "/C rmdir /s /q ""{app}\restore"""; Flags: runhidden

[UninstallDelete]
; Supprimer les fichiers créés par l'application
Type: files; Name: "{app}\business_manager.db"
Type: files; Name: "{app}\app_debug.log"
Type: files; Name: "{app}\token.json"
Type: files; Name: "{userappdata}\BusinessManager\*"

[Code]
// Script Pascal pour personnaliser l'installation
procedure InitializeWizard();
begin
  // Personnaliser l'apparence
  WizardForm.WelcomeLabel1.Caption := 'Bienvenue dans l''installation de Business Manager';
  WizardForm.WelcomeLabel2.Caption := 'Cette installation va configurer Business Manager sur votre ordinateur.' + #13#10 + #13#10 + 'Assurez-vous d''avoir un compte Google pour utiliser la fonction de sauvegarde cloud.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    // Créer un raccourci dans le dossier de l'utilisateur
    CreateDir(ExpandConstant('{userappdata}\BusinessManager'));
  end;
end;

function InitializeUninstall(): Boolean;
begin
  // Demander confirmation avant désinstallation
  if MsgBox('Voulez-vous vraiment désinstaller Business Manager ?' + #13#10 + 
            'Les sauvegardes locales dans le dossier "backups" seront conservées.', 
            mbConfirmation, MB_YESNO) = IDYES then
    Result := True
  else
    Result := False;
end;