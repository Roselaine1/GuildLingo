@echo off
title GuildLingo bridge test
cd /d "%~dp0GuildLingo-app"
python -c "import numpy, mss, win32gui" 2>nul
if errorlevel 1 (
  echo GuildLingo needs three Python packages that are not installed yet.
  echo Install them once yourself by running this command, then start GuildLingo again:
  echo.
  echo     python -m pip install numpy mss pywin32
  echo.
  pause
  exit /b 1
)
python -m guildlingo.bridge_test
echo.
pause
