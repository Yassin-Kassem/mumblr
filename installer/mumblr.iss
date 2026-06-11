; mumblr.iss
; Inno Setup 6+ script for Mumblr
;
; HOW TO BUILD
; ------------
; 1. Install Inno Setup 6 from https://jrsoftware.org/isinfo.php
; 2. Open this file in the Inno Setup Compiler (or right-click → Compile)
; 3. The installer lands at installer\output\Mumblr_Setup.exe
;
; WHAT THE INSTALLER DOES
; -----------------------
; • Installs all app files to %LOCALAPPDATA%\Mumblr\
; • Bundles the developer's venv (torch, faster-whisper, PySide6, etc.)
; • Runs "python -m venv --upgrade" after install so the bundled venv works
;   from the new install path on ANY machine that has Python 3.10+.
; • Creates Start Menu and (optional) Desktop shortcuts.
; • Optionally adds Mumblr to Windows startup.
; • Writes no files outside %LOCALAPPDATA%\Mumblr\ except the optional
;   startup registry key (HKCU — no UAC required).

#define AppName      "Mumblr"
#define AppVersion   "1.0"
#define AppPublisher "Mumblr"
#define AppLaunchExe "venv\Scripts\pythonw.exe"
#define AppLaunchArg """{app}\main.py"""

; ── General setup ────────────────────────────────────────────────────────────

[Setup]
AppId={{6F3A2E1D-9B4C-4D7A-8E6F-A1B2C3D4E5F6}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppVerName={#AppName} {#AppVersion}

; Install to user's local app data — no admin rights needed
DefaultDirName={localappdata}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes

; No UAC prompt — HKCU + %LOCALAPPDATA% only
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

; Output
OutputDir=output
OutputBaseFilename=Mumblr_Setup

; Compression — lzma2/max gives the best ratio for Python bytecode + DLLs
Compression=lzma2/max
SolidCompression=yes

; UI
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppLaunchExe}
CloseApplications=yes
RestartApplications=no

; 64-bit only (torch/CUDA are x64)
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

; ── Optional tasks presented to the user ─────────────────────────────────────

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"
Name: "startup"; Description: "Start Mumblr &automatically when Windows starts"; GroupDescription: "Additional options:"

; ── Files ────────────────────────────────────────────────────────────────────

[Files]
; Entry point + utilities
Source: "..\main.py";                  DestDir: "{app}";         Flags: ignoreversion
Source: "..\requirements.txt";         DestDir: "{app}";         Flags: ignoreversion
Source: "download_model.py";           DestDir: "{app}";         Flags: ignoreversion

; mumblr package
Source: "..\mumblr\__init__.py";       DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\config_loader.py";  DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\overlay.py";        DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\recorder.py";       DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\settings.py";       DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\transcriber.py";    DestDir: "{app}\mumblr";  Flags: ignoreversion
Source: "..\mumblr\tray.py";           DestDir: "{app}\mumblr";  Flags: ignoreversion

; Assets (logo etc.)
Source: "..\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs

; config.json — only written on FIRST install; upgrades keep the user's settings
Source: "..\config.json"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall

; Bundled venv — the entire Python environment (torch, CUDA DLLs, faster-whisper, etc.)
; __pycache__ and compiled .pyc files are excluded; Python regenerates them at runtime.
Source: "..\venv\*"; DestDir: "{app}\venv"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*.pyc,*.pyo,__pycache__"

; ── Shortcuts ────────────────────────────────────────────────────────────────

[Icons]
; Start Menu
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppLaunchExe}"; Parameters: {#AppLaunchArg}; WorkingDir: "{app}"; Comment: "Push-to-Talk Voice Transcription"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"

; Desktop (opt-in task)
Name: "{commondesktop}\{#AppName}"; Filename: "{app}\{#AppLaunchExe}"; Parameters: {#AppLaunchArg}; WorkingDir: "{app}"; Comment: "Push-to-Talk Voice Transcription"; Tasks: desktopicon

; ── Registry ─────────────────────────────────────────────────────────────────

[Registry]
; Windows startup entry (opt-in task) — HKCU, no admin needed
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppLaunchExe}"" ""{app}\main.py"""; Flags: uninsdeletevalue; Tasks: startup

; ── Post-install steps ───────────────────────────────────────────────────────

[Run]
; 1. Fix venv paths — patches pyvenv.cfg so the bundled venv works from the
;    install directory on this machine (not just the developer's machine).
Filename: "{code:GetPythonExe}"; Parameters: "-m venv --upgrade ""{app}\venv"""; Flags: runhidden waituntilterminated; StatusMsg: "Configuring Python environment…"

; 2. Pre-download the Whisper model into %USERPROFILE%\.cache\huggingface\hub\
;    so Mumblr starts instantly on first launch with no download delay.
;    download_model.py handles failures silently — if offline, Mumblr will
;    download the model itself on first use instead.
Filename: "{app}\venv\Scripts\python.exe"; Parameters: """{app}\download_model.py"" medium"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; StatusMsg: "Downloading Whisper model (~750 MB, internet required)…"

; 3. Optional: launch Mumblr immediately after install
Filename: "{app}\{#AppLaunchExe}"; Parameters: {#AppLaunchArg}; WorkingDir: "{app}"; Description: "Launch {#AppName} now"; Flags: nowait postinstall skipifsilent

; ── Cleanup on uninstall ─────────────────────────────────────────────────────

[UninstallDelete]
; Remove the log file Mumblr writes at runtime
Type: files; Name: "{app}\mumblr.log"
; Remove __pycache__ dirs Python creates at runtime (not tracked by installer)
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\mumblr\__pycache__"
; Remove venv\Lib\site-packages\*\__pycache__ created at runtime
Type: filesandordirs; Name: "{app}\venv\Lib\site-packages\*\__pycache__"

; ── Pascal script — Python detection ─────────────────────────────────────────

[Code]

var
  PythonExePath: string;

{ Search registry for Python 3.10+ in both HKLM and HKCU.
  Tries newest versions first so we pick the best available. }
function FindPythonExe: string;
var
  Versions: array[0..4] of string;
  i: Integer;
  ExePath: string;
begin
  Versions[0] := '3.13';
  Versions[1] := '3.12';
  Versions[2] := '3.11';
  Versions[3] := '3.10';

  for i := 0 to 3 do
  begin
    { System-wide install (e.g. official python.org installer with "all users") }
    if RegQueryStringValue(HKLM,
        'SOFTWARE\Python\PythonCore\' + Versions[i] + '\InstallPath',
        'ExecutablePath', ExePath) then
      if FileExists(ExePath) then
      begin
        Result := ExePath;
        Exit;
      end;

    { Per-user install (default for python.org installer or Microsoft Store) }
    if RegQueryStringValue(HKCU,
        'SOFTWARE\Python\PythonCore\' + Versions[i] + '\InstallPath',
        'ExecutablePath', ExePath) then
      if FileExists(ExePath) then
      begin
        Result := ExePath;
        Exit;
      end;
  end;

  Result := '';
end;

function GetPythonExe(Param: string): string;
begin
  Result := PythonExePath;
end;

{ Check Python is present before allowing install to proceed }
function InitializeSetup: Boolean;
begin
  PythonExePath := FindPythonExe;

  if PythonExePath = '' then
  begin
    MsgBox(
      'Python 3.10 or later is required but was not found.' + #13#10#13#10 +
      'Please install Python from: https://www.python.org/downloads/' + #13#10#13#10 +
      'Check "Add Python to PATH" during installation, then run this installer again.',
      mbError, MB_OK
    );
    Result := False;
  end
  else
    Result := True;
end;
