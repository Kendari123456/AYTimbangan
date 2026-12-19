; Inno Setup script - buka dengan Inno Setup (jrsoftware.org), lalu tekan Compile (F9)
; Jalankan buat_exe.bat dulu sampai folder dist\TimbanganTPS.exe ada.
[Setup]
AppName=Software Timbangan TPS
AppVersion=1.0
DefaultDirName={autopf}\TimbanganTPS
DefaultGroupName=Timbangan TPS
OutputBaseFilename=Setup_TimbanganTPS
OutputDir=installer_output
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
UninstallDisplayIcon={app}\TimbanganTPS.exe

[Dirs]
; folder harus bisa ditulis agar database & pengaturan tersimpan
Name: "{app}"; Permissions: users-modify

[Files]
Source: "dist\TimbanganTPS.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\logo.jpg"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Timbangan TPS"; Filename: "{app}\TimbanganTPS.exe"
Name: "{autodesktop}\Timbangan TPS"; Filename: "{app}\TimbanganTPS.exe"

[Run]
Filename: "{app}\TimbanganTPS.exe"; Description: "Jalankan Timbangan TPS"; Flags: nowait postinstall skipifsilent
