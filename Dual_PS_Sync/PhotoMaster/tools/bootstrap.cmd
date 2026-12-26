@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PM_MODE=Standalone"
if /i "%~1"=="Photoshop" set "PM_MODE=Photoshop"
set "PM_CHECK=import sys,sysconfig,tkinter,venv;sys.exit(0 if sysconfig.get_platform()=='win-amd64' and (3,10)<=sys.version_info[:2]<=(3,12) else 1)"
if /i "%~1"=="Setup" goto wizard
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -I "tools\setup_environment.py" "%PM_MODE%" --ready-only
  if not errorlevel 1 goto done
)
:wizard
call :detect
if defined PM_PY goto launch
powershell.exe -NoProfile -STA -Command "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Windows.Forms; $note=Get-Content -Raw -Encoding UTF8 -LiteralPath 'tools\python_prompt.txt'; if ([Windows.Forms.MessageBox]::Show($note, 'Photo Master 4.1 - Setup', 'OKCancel', 'Question') -ne 'OK') {exit 2}"
if "%errorlevel%"=="2" goto done
if errorlevel 1 goto failed
echo Python 3.10-3.12 x64 not found. Installing Python 3.12.10 for this user...
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $p=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()+'.exe'); try { $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -TimeoutSec 180 -UseBasicParsing 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $p; $sig=Get-AuthenticodeSignature -LiteralPath $p; if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'Python Software Foundation') {throw 'Python signature check failed'}; $proc=Start-Process -FilePath $p -ArgumentList '/quiet InstallAllUsers=0 Include_launcher=1 InstallLauncherAllUsers=0 Include_tcltk=1 Include_test=0 Include_pip=1 PrependPath=0 AssociateFiles=1' -Wait -PassThru; if ($proc.ExitCode -ne 0) {throw ('Installer exit '+$proc.ExitCode)} } finally { Remove-Item -LiteralPath $p -ErrorAction SilentlyContinue }"
if errorlevel 1 goto failed
call :detect
if not defined PM_PY goto failed
:launch
"%PM_PY%" -I "tools\setup_environment.py" "%PM_MODE%" --wizard
if errorlevel 1 goto failed
:done
popd
exit /b 0

:detect
set "PM_PY="
if defined PHOTOMASTER_PYTHON call :probe "%PHOTOMASTER_PYTHON%"
if defined PM_PY exit /b 0
for %%V in (312 311 310) do (
  call :probe "%LocalAppData%\Programs\Python\Python%%V\python.exe"
  call :probe "%ProgramFiles%\Python%%V\python.exe"
)
if defined PM_PY exit /b 0
for %%V in (3.12 3.11 3.10) do (
  for /f "delims=" %%I in ('py -%%V -I -c "import sys; print(sys.executable)" 2^>nul') do call :probe "%%I"
)
if defined PM_PY exit /b 0
for /f "delims=" %%I in ('where.exe python.exe 2^>nul ^| findstr.exe /i /v "WindowsApps"') do call :probe "%%I"
if not defined PM_PY call :probe "%CD%\.venv\Scripts\python.exe"
exit /b 0

:probe
if defined PM_PY exit /b 0
if not exist "%~1" exit /b 0
"%~1" -I -c "%PM_CHECK%" >nul 2>&1
if not errorlevel 1 set "PM_PY=%~1"
exit /b 0

:failed
echo Setup failed. Check Internet, write access, Python x64 and setup.log.
popd
pause
exit /b 1
