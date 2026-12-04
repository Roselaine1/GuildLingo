@echo off
title GuildLingo Prompt Lab
cd /d "%~dp0GuildLingo-app"
echo Testing qwen3:8b ...
python -m guildlingo.promptlab qwen3:8b
echo.
echo Now the same with qwen3:14b (close WoW first so it fits) ...
pause
python -m guildlingo.promptlab qwen3:14b
echo.
pause
