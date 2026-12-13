#ifndef AppVersion
  #define AppVersion GetEnv("LRNMATH_RELEASE_VERSION")
#endif
#if AppVersion == ""
  #error Define LRNMATH_RELEASE_VERSION before building the installer.
#endif

[Setup]
AppId={{A43F8C5E-62E5-4A19-8E0E-7CB695A61F19}
AppName=LrnMath
AppVersion={#AppVersion}
AppPublisher=LrnMath
DefaultDirName={localappdata}\Programs\LrnMath
DefaultGroupName=LrnMath
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
OutputDir=..\dist\release
OutputBaseFilename=LrnMath-Setup
SetupIconFile=..\assets\lrnmath.ico
UninstallDisplayIcon={app}\LrnMath.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked

[Files]
Source: "..\dist\release\LrnMath.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\LrnMath"; Filename: "{app}\LrnMath.exe"
Name: "{autodesktop}\LrnMath"; Filename: "{app}\LrnMath.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LrnMath.exe"; Description: "Запустить LrnMath"; Flags: postinstall nowait skipifsilent
