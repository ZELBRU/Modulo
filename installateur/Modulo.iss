; Installateur de Modulo (Inno Setup 6). Construit par construire.py / GitHub Actions.
; La version est fournie par la variable d'environnement MODULO_VERSION (défaut 1.0.0).
#define Version GetEnv("MODULO_VERSION")
#if Version == ""
  #define Version "1.0.0"
#endif

[Setup]
AppId={{6F3B8C1E-2D54-4B7A-9E0C-7A1D5B3C9F42}
AppName=Modulo
AppVersion={#Version}
AppVerName=Modulo {#Version}
AppPublisher=ZELBRU
DefaultDirName={autopf}\Modulo
DefaultGroupName=Modulo
DisableProgramGroupPage=yes
; Page « Dossier d'installation » toujours proposée (l'utilisateur choisit où installer Modulo).
DisableDirPage=no
AllowNoIcons=yes
LicenseFile=licence_fr.txt
SetupIconFile=..\modulo.ico
UninstallDisplayIcon={app}\Modulo.exe
UninstallDisplayName=Modulo
OutputDir=..\dist
OutputBaseFilename=Modulo-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Installation pour l'utilisateur courant : aucune demande de droits administrateur.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
VersionInfoVersion={#Version}
VersionInfoProductName=Modulo
VersionInfoDescription=Installation de Modulo

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci vers Modulo.exe sur le &Bureau (seul le raccourci est placé sur le Bureau)"; GroupDescription: "Raccourcis :"
Name: "startmenuicon"; Description: "Créer un raccourci vers Modulo.exe dans le menu &Démarrer"; GroupDescription: "Raccourcis :"

[Files]
Source: "..\dist\Modulo\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Modulo"; Filename: "{app}\Modulo.exe"; Tasks: desktopicon
Name: "{autoprograms}\Modulo"; Filename: "{app}\Modulo.exe"; Tasks: startmenuicon

[Run]
Filename: "{app}\Modulo.exe"; Description: "Lancer Modulo"; Flags: nowait postinstall skipifsilent
