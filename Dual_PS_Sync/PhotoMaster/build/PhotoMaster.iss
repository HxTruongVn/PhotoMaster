#ifndef PMVersion
  #error PMVersion is required
#endif
#ifndef PMSource
  #error PMSource is required
#endif
[Setup]
AppId=com.photomaster.desktop
AppName=Photo Master
AppVersion={#PMVersion}
DefaultDirName={localappdata}\Programs\PhotoMaster
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
DisableDirPage=no
OutputBaseFilename=PhotoMaster_Setup
UninstallDisplayIcon={app}\PhotoMaster.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "{#PMSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userprograms}\Photo Master\Photo Master"; Filename: "{app}\PhotoMaster.exe"; Parameters: "--standalone"
Name: "{userprograms}\Photo Master\Photo Master Photoshop"; Filename: "{app}\PhotoMaster.exe"; Parameters: "--photoshop"
Name: "{userprograms}\Photo Master\Photo Master Setup"; Filename: "{app}\PhotoMaster.exe"; Parameters: "--setup"
[Run]
Filename: "{app}\PhotoMaster.exe"; Parameters: "--setup"; Description: "Photo Master Setup"; Flags: nowait postinstall skipifsilent
