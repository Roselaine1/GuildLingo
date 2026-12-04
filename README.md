# GuildLingo 0.2.7: live translation in a console window

Chat from WoW is translated by your local model (Ollama, `qwen3:8b`) and printed in a window next to the game. The overlay over your chat frame comes in the next version.

## 1. Install or update the addon

1. Copy the `GuildLingo` folder into `World of Warcraft\_forever_\Interface\AddOns\`, replacing the old one. It holds `Bridge.lua`, `Core.lua`, `GuildLingo.toc` and `GuildLingo_Forever.toc`.
2. In WoW, type `/reload`.

The colored strip in the top-left corner now only shows for a moment when a chat line is sent. When chat is quiet, nothing is visible.

## 1b. Turn off WoW's message censoring

In **Options → Social**, set **Censor Messages** to **No-one**, and untick **Mature Language Filter**. Otherwise WoW replaces messages it thinks are rude (common Mexican slang like *wey* triggers it) with "Message from … is potentially inappropriate", and addons never see the real text. GuildLingo skips those placeholders.

## 1c. Python packages (once)

GuildLingo never downloads or installs anything by itself. Install its three packages once from a Command Prompt:

```
python -m pip install numpy mss pywin32
```

If one is missing, the launchers tell you and stop.

## 2. Make sure Ollama is running

Ollama should be in your system tray. If you closed it, start it from the Start menu. GuildLingo loads the model when WoW is open and frees your graphics card 60 seconds after WoW closes.

## 3. Start GuildLingo

Double-click **`Start GuildLingo.bat`** and leave the window open next to WoW. Spanish or other foreign lines get their English printed right under them:

```
06:20:14.201 [GUILD] Chuyito Ramos: nmms wey ya llegue alv
             → No way dude, I finally made it lol (es)
```

- English lines, your own lines, and short lines like "gg" or "lol" get no translation.
- Laughter such as "jajaja" shows as "(laughing)".
- Lines seen before come from memory instantly.
- The first translation after starting can take a few seconds while the model loads.

## Your glossary and log

The window's first line shows where your files are (usually `%APPDATA%\GuildLingo`):

- **`glossary.json`**: add your guild's nicknames and slang. Example:
  ```json
  {
    "keep_names": ["Chuy", "Lupita"],
    "es": { "jalas": "you in? / you coming?", "la banda": "our raid group" }
  }
  ```
  Restart GuildLingo after editing.
- **`log\`**: one file per day with every translation. It stays on your PC.
- **`settings.json`**: set `"model": "qwen3:14b"` here if you ever want the bigger model.

## Please check

- [ ] A guildie's Spanish line gets a sensible English line under it within about 1–2 seconds.
- [ ] Your own lines aren't translated. After you say something once, it knows your exact name.
- [ ] A Spanish Trade line with an item link keeps the link exactly.
- [ ] No camera stutter in WoW while it runs.
- [ ] Quit WoW, wait a minute, and run `ollama ps` in a terminal: no model should be listed.

`Start Bridge Test.bat` and `Diagnose.bat` are still included for troubleshooting.
