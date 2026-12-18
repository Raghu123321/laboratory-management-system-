[Setup]
AppName=Laboratory System
AppVersion=2.0
PrivilegesRequired=admin
DefaultDirName={sd}\LaboratorySystem
DefaultGroupName=Laboratory System
OutputBaseFilename=LaboratorySystemSetup
OutputDir=dist
Compression=lzma
SolidCompression=yes
SetupIconFile=AppIcon.ico

[Files]
Source: "dist\LaboratorySystem.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{commondesktop}\Laboratory System"; Filename: "{app}\LaboratorySystem.exe"
Name: "{group}\Laboratory System"; Filename: "{app}\LaboratorySystem.exe"

[Run]
Filename: "{app}\LaboratorySystem.exe"; Description: "Launch Application"; Flags: nowait postinstall skipifsilent
