@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1
call tools\bootstrap.cmd Standalone
popd
