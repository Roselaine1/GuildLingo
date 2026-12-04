@echo off
title GuildLingo Prompt Lab (TranslateGemma)
cd /d "%~dp0GuildLingo-app"
echo This compares Google's TranslateGemma translation models. Download them yourself first:
echo     ollama pull translategemma:4b
echo     ollama pull translategemma:12b
echo.
pause
python -m guildlingo.promptlab translategemma:4b
echo.
echo Now the 12B (close WoW first so it fits) ...
pause
python -m guildlingo.promptlab translategemma:12b
echo.
pause
