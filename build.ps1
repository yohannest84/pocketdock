param([string]$Python="python")
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$dst=Join-Path $PSScriptRoot 'dist\PocketDock'
$mirror=Join-Path $dst 'Mirror My Pixel'
& $Python -m PyInstaller --noconfirm --windowed --onedir --noupx --name PocketDock --icon PocketDock.ico --add-data 'thumbs.jar:.' --add-data 'Setup.txt:.' --collect-submodules winrt --collect-submodules bleak.backends.winrt --hidden-import win32timezone --hidden-import win32com.server.policy --hidden-import win32com.server.util --hidden-import win32com.shell.shell --exclude-module tkinter --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtNetwork desk.py
if($LASTEXITCODE){throw 'Windows app build failed'}
New-Item -ItemType Directory -Path $mirror -Force | Out-Null
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /target:winexe /nologo /optimize+ /win32icon:PocketDock.ico "/out:$mirror\PixelMirror.exe" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.FileSystem.dll PixelMirror.cs MirrorSetup.cs
if($LASTEXITCODE){throw 'Launcher build failed'}
Copy-Item -LiteralPath Setup.txt,NOTICE.txt,THIRD_PARTY.md -Destination $dst
Copy-Item -LiteralPath licenses -Destination $dst -Recurse
& $Python tools\notices.py
if($LASTEXITCODE){throw 'Could not collect notices'}
& $Python -c "import shutil; shutil.make_archive('dist/PocketDock-v1.0.0-win-x64','zip','dist','PocketDock')"
if($LASTEXITCODE){throw 'Archive creation failed'}
$check=Start-Process -FilePath "$dst\PocketDock.exe" -ArgumentList "--self-check" -Wait -PassThru -WindowStyle Hidden
if($check.ExitCode -ne 0){throw "Packaged app self-check failed"}
Get-FileHash 'dist\PocketDock-v1.0.0-win-x64.zip'
