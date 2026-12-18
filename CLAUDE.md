# GuildLingo: notes for Claude

Live chat translator for **World of Warcraft: Forever**. There are two parts:
- a small Lua addon that draws chat as a pixel strip
- a Python app that reads the strip off the screen and translates with a local model (Ollama)

## Hard rules (from the repo owner)

- **Nothing may download and run code on its own.** No auto-updaters, no self-installing dependencies, no hidden PowerShell, and no fetching scripts from GitHub or anywhere else. Launchers only *check* that packages are installed and tell the user the `pip install` command to run.
- **No scheduled tasks**, and no startup or registry entries.
- **Fetch before you push.** Other chats push to this repo too. Rebase onto the latest `origin/main` and never force-push.
- **Public repo:** keep personal details out of code, docs, tests and commit messages. Use made-up names in tests (e.g. "Ana Torres").
- The app's only network use is the local Ollama server at `127.0.0.1:11434`.

## WoW: Forever facts

- Forever runs the modern Mainline client: interface `16001, 16002`, folder `World of Warcraft\_forever_\Interface\AddOns\`, and both `GuildLingo_Forever.toc` and `GuildLingo.toc`.
- Midnight addon restrictions apply. **Chat text is a secret value inside dungeons and raids**, so check `issecretvalue()` and skip those lines.
- There are no realms. Names are "First Surname"; keep them whole.
- WoW's **Censor Messages** setting (Options → Social) replaces flagged lines with a `|Hcensoredmessage:` placeholder. Users should set it to "No-one".

## Layout

- `addon/GuildLingo/`:
  - `Bridge.lua`: encoder, byte-identical to the Python protocol
  - `Core.lua`: strip, send queue, chat capture
  - `Hidden.lua`: hidden-value (secret) checks, a copy of a file shared with other addons (its original and `sync.py` live in the StealthCombatUI repo's `shared/` folder)
- `app/guildlingo/`:
  - `protocol`, `messages`, `reassembler`, `decoder`, `capture`: the pixel bridge
  - `langguess`, `glossary`, `textclean`, `ollama`, `translator`, `storage`: translation
  - `live`: the app (console + overlay)
  - `overlay_model`, `overlay_view`: the overlay (logic, tkinter window)
  - `replies`: `/tr` replies (clipboard, parts, retry)
  - `promptlab`, `diagnose`: tools
- `tests/vectors/`: shared Lua/Python test vectors. Regenerate with `app/tools/make_vectors.py`.
- `docs/superpowers/`: design (`specs/`) and implementation plans (`plans/`).

## Tests

- Python: `cd app && python -m pytest -q`
- Lua (LuaJIT): `luajit addon/tests/test_bridge.lua && luajit addon/tests/test_core.lua`

Every change keeps both suites green. Real captures from the user's screen live in `app/tests/fixtures/` as regression tests.

## Translation choices (measured, don't undo without re-testing in Prompt Lab)

- **Plain-text answers, never JSON-constrained output.** Forcing JSON made qwen3 fail on slang and run 4–20× slower.
- **The model gets the original line plus a copy with slang replaced** by its meaning from the glossary.
- **No tone tags.** The model applied them almost at random.
- **Default model `qwen3:8b`**, which runs next to WoW without stutter on a 16 GB card. `qwen3:14b` is better but made WoW stutter.
