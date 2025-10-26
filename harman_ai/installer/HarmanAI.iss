; Inno Setup script skeleton for Harman AI Supreme
[Setup]
AppName=Harman AI Supreme
AppVersion=0.1.0
DefaultDirName={pf64}\Harman AI Supreme
DefaultGroupName=Harman AI Supreme
OutputDir=dist
OutputBaseFilename=HarmanAI_Setup
Compression=lzma
SolidCompression=yes

[Files]
Source="..\packaging\dist\HarmanVoice.exe"; DestDir="{app}"; Flags: ignoreversion
Source="..\packaging\dist\HarmanDesktop.exe"; DestDir="{app}"; Flags: ignoreversion

[Icons]
Name="{group}\Harman AI Supreme"; Filename="{app}\HarmanDesktop.exe"
