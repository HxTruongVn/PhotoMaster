@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
if defined PHOTOMASTER_PYTHON goto custom
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -I build\release.py %*
  goto done
)
where.exe py.exe >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -I build\release.py %*
goto done
:fallback
python.exe -I build\release.py %*
goto done
:custom
"%PHOTOMASTER_PYTHON%" -I build\release.py %*
:done
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" echo Build failed. See BUILD.md.
exit /b %RC%
