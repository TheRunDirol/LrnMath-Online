#define AppName "LrnMath"
#ifndef DesktopSource
  #error Pass /DDesktopSource with the newly built Desktop directory.
#endif
#ifndef AppVersion
  #define AppVersion "1.0.4"
#endif

[Setup]
AppId={{E1EAC853-96E1-48CB-AD45-87DD9BF12DF4}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\LrnMath
DefaultGroupName=LrnMath
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=LrnMath-Setup
SetupIconFile=..\assets\lrnmath.ico
WizardImageFile=art\wizard.bmp
WizardSmallImageFile=art\wizard-small.bmp
WizardStyle=modern dark
WizardImageBackColor=#0C2437
WizardSmallImageBackColor=#0C2437
DisableWelcomePage=no
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\LrnMath.exe
Uninstallable=yes
CreateUninstallRegKey=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
WelcomeLabel1=Добро пожаловать в LrnMath
WelcomeLabel2=Установщик добавит LrnMath Desktop на ваш компьютер.%n%nИзучайте высшую математику с теорией, практикой, экзаменами, графиками и математической лабораторией.%n%nНажмите «Далее», чтобы продолжить.

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked

[Files]
Source: "{#DesktopSource}\*"; DestDir: "{app}"; Excludes: "*.env,*.sqlite*,*.db,*.log,ai_diagnostics.jsonl*"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LrnMath"; Filename: "{app}\LrnMath.exe"
Name: "{autodesktop}\LrnMath"; Filename: "{app}\LrnMath.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LrnMath.exe"; Description: "Запустить LrnMath"; Flags: nowait postinstall skipifsilent
