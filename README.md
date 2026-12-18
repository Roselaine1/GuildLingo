# GuildLingo 0.4.0

Live translation of WoW: Forever chat with a local AI model (Ollama) that runs on your own PC.
- **Reading:** foreign-language chat is translated into English and shown in a thin strip right above your chat frame.
- **Replying:** type `/tr` plus your message in English, and the translation is waiting on your clipboard. You press **Ctrl+V** and **Enter** yourself.

GuildLingo never sends chat for you and never downloads or runs anything by itself.

## One-time setup

1. **Get the repo** with GitHub Desktop (File → Clone repository → `GuildLingo`). Note where it lands, e.g. `C:\Users\<you>\Documents\GitHub\GuildLingo`.
2. **Link the addon** so WoW always uses the repo's copy. Delete any old `GuildLingo` folder in AddOns first. Then open a Command Prompt and run this once, using your real paths:
   ```
   mklink /J "C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\GuildLingo" "C:\Users\<you>\Documents\GitHub\GuildLingo\addon\GuildLingo"
   ```
3. **Python packages** (GuildLingo never installs these itself):
   ```
   python -m pip install numpy mss pywin32
   ```
4. **Ollama** running, with the model downloaded: `ollama pull qwen3:8b`.
5. **In WoW:**
   - **Options → Social → Censor Messages:** set it to **No-one**, and untick **Mature Language Filter**. Otherwise WoW hides slang-heavy lines from addons.
   - **Display mode:** **Windowed** or **Windowed (Fullscreen)**.

## Updating

In GitHub Desktop, click **Fetch origin**, then **Pull**. In WoW, type `/reload`, and restart **Start GuildLingo.bat**. Thanks to the link from setup step 2, the addon updates along with everything else.

## Using it

Double-click **`Start GuildLingo.bat`**. To stop it, close its console window.

### Reading chat

- Translations appear above your chat frame as `[G] Name:` in the channel's color, with the English underneath, and fade after 30 seconds.
- **Click a line** to show the original and the slang notes. Clicking doesn't take focus from WoW, and empty space passes clicks through to the game.
- If your chat frame is hidden or faded, new lines only pop up for 8 seconds.
- English lines, your own lines and short lines like "gg" aren't translated. Laughter shows as "(laughing)".

### Replying

| Command | Sends to |
|---|---|
| `/tr <English>` | the channel of the last person who spoke (guild, party, raid, instance, say, or whoever whispered you) |
| `/trg` `/tro` `/trp` `/trr` `/tri` `/trs` | guild, officer, party, raid, instance, say |
| `/trw First Surname <English>` | a whisper to that player |
| `/tr` on its own | the last request again (asks the model for another try) |

How a reply works:
1. You press Enter on your `/tr` line.
2. WoW's chat box reopens on the right channel, and the clipboard is cleared.
3. About a second later you hear a soft beep. The overlay shows the translation, what it **says back** in English, and **Ctrl+V ready**.
4. You press **Ctrl+V**, read it, and press **Enter**.

Details:
- Replies use the language that channel or person speaks (Mexican Spanish by default), in casual gamer style.
- Replies use feminine forms by default. Set `"reply_as"` in `settings.json` to `""` to turn that off.
- Long replies are split into parts that fit WoW's limit. After you send part 1, part 2 is put on your clipboard: press Enter, then Ctrl+V again.

## Your files

The console window's first line shows the folder (usually `%APPDATA%\GuildLingo`):
- **`glossary.json`**: your guild's nicknames and slang, e.g. `{"keep_names": ["Chuy"], "es": {"jalas": "you in?"}}`
- **`settings.json`**:
  - `"model"`
  - `"overlay"`, `"overlay_seconds"`, `"popup_seconds"`, `"overlay_lines"`
  - `"reply_as"`
  - `"capture"`, `"hide_strip"`
- **`log\`**: one file per day of translations. It stays on your PC.

## Tools

- **Start GuildLingo (test mode).bat:** also translates your own lines, for whisper-yourself tests.
- **Diagnose.bat:** shows what the app sees. Its last section says whether you can **hide the color strip completely**. If it reports "works … strip readable: True", set `"capture": "window"` and `"hide_strip": true` in `settings.json`.
- **Prompt Lab.bat** and **Prompt Lab (TranslateGemma).bat:** compare models and prompt styles. Download any model first with `ollama pull …`.
- **Start Bridge Test.bat:** prints raw chat from the addon.

## For developers

See `CLAUDE.md`, plus `docs/superpowers/` for the design and plans.
- Python tests: `cd app && python -m pytest -q`
- Lua tests: `luajit addon/tests/test_bridge.lua && luajit addon/tests/test_core.lua`

## Code checks

Every push runs `.github/workflows/checks.yml`: `python3 addon/tests/checks/lua51_check.py addon/GuildLingo` (nothing newer than the game's Lua 5.1), `luacheck addon/GuildLingo` (unused variables and functions; settings in `.luacheckrc`) and `python3 addon/tests/checks/dead_exports.py addon/GuildLingo addon/tests` (functions shared between files that nothing calls). These files are copies: the one copy lives in StealthCombatUI's `shared/` folder, and `shared/sync.py` updates them here.
