@echo off
setlocal
set "STUDIO_ROOT=%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $root=$env:STUDIO_ROOT; $exe=Join-Path $root 'UMAP Studio.exe'; if(!(Test-Path -LiteralPath $exe -PathType Leaf)){throw 'Please extract the complete portable app first.'}; $link=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'UMAP Studio.lnk'; $shell=New-Object -ComObject WScript.Shell; $sc=$shell.CreateShortcut($link); if((Test-Path -LiteralPath $link) -and [IO.Path]::GetFileName($sc.TargetPath) -ne 'UMAP Studio.exe'){throw 'An unrelated shortcut already exists. Rename that shortcut first.'}; $sc.TargetPath=$exe; $sc.WorkingDirectory=[IO.Path]::GetDirectoryName($exe); $sc.Arguments=''; $sc.Description='UMAP Studio - Single-cell visualization'; $sc.IconLocation=$exe+',0'; $sc.WindowStyle=1; $sc.Save(); Write-Output 'UMAP Studio desktop shortcut created.'"
if errorlevel 1 (
  pause
  exit /b 1
)
endlocal
