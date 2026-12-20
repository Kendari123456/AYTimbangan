; Inno Setup script - buka dengan Inno Setup (jrsoftware.org), lalu tekan Compile (F9)
; Jalankan buat_exe.bat dulu sampai folder dist\TimbanganAY.exe ada.
[Setup]
AppName=Software Timbangan AY
AppVersion=1.0
DefaultDirName={autopf}\TimbanganAY
DefaultGroupName=Timbangan AY
OutputBaseFilename=Setup_TimbanganAY
OutputDir=installer_output
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
UninstallDisplayIcon={app}\TimbanganAY.exe

[Dirs]
; folder harus bisa ditulis agar database & pengaturan tersimpan
Name: "{app}"; Permissions: users-modify

[Files]
Source: "dist\TimbanganAY.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\logo.jpg"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Timbangan AY"; Filename: "{app}\TimbanganAY.exe"
Name: "{autodesktop}\Timbangan AY"; Filename: "{app}\TimbanganAY.exe"

[Run]
Filename: "{app}\TimbanganAY.exe"; Description: "Jalankan Timbangan AY"; Flags: nowait postinstall skipifsilent
