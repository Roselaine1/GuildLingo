@echo off
title GuildLingo diagnose
cd /d "%~dp0app"
python -m guildlingo.diagnose
echo.
pause
