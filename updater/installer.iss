; *****
; Author: Harman AI Codex Team
; Purpose: Inno Setup script stub for Harman AI Supreme installer.
; TODOs:
;     - Include real file outputs from build pipelines.
;     - Configure code signing and auto-update integration.
; *****
[Setup]
AppName=Harman AI Supreme
AppVersion=0.1.0
DefaultDirName={pf64}\\HarmanAI\\Supreme
DefaultGroupName=Harman AI Supreme
OutputBaseFilename=HarmanAI_Setup
Compression=lzma
SolidCompression=yes

[Files]
Source: "dist\\harman_core.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\\AgentService.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\\HarmanAI.UI.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\\Harman AI Supreme"; Filename: "{app}\\HarmanAI.UI.exe"
Name: "{commondesktop}\\Harman AI Supreme"; Filename: "{app}\\HarmanAI.UI.exe"

[Run]
Filename: "{app}\\HarmanAI.UI.exe"; Description: "Launch Harman AI Supreme"; Flags: nowait postinstall skipifsilent
