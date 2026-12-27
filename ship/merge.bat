@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Do not start an older ship.bat that would ignore the switch and publish.
findstr.exe /l /c:"--merge-only" "%~dp0ship.bat" >nul || (
    >&2 echo This version of ship.bat does not support branch-only synchronization.
    if /i not "%~1"=="--no-pause" pause
    exit /b 1
)
rem Transfer control so switching branches can safely replace this file.
"%~dp0ship.bat" --merge-only %*
