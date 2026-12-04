@echo off
title GuildLingo diagnose
cd /d "%~dp0GuildLingo-app"
python -m guildlingo.diagnose
echo.
pause
