# GuildLingo: design

*Live chat translator for WoW: Forever. Design for review, revised 2026-12-01*

## Why

The player is in a guild that chats in casual Mexican Spanish and wants to **understand what people say in any chat channel as it happens**, and to **reply in their language in a way that sounds natural and is actually correct**. They doesn't want stiff, often-wrong "Google Translate" output. Gamer chat is casual and full of slang and shorthand (*wey, nmms, alv, ntp, kkkk, vlw, kp*), which dictionary-style translators break on. Since WoW realms mix languages, it should handle every language commonly seen in the game, not just Spanish.

## Goals

- **Detect the language of every chat line on every channel** (guild, party, raid, whispers, say/yell, General, Trade, LFG). Translate anything that isn't English into English in about a second, shown on top of the game's chat. English lines are left alone.
- **Reply without leaving the game or clicking anything:** the player types English in WoW's own chat box, and the translation in the other person's language is waiting for a single Ctrl+V.
- Let her **check the meaning before sending** (back-translation).
- Run on the player's own PC (a 16 GB graphics card) with no internet service by default.

## Languages

English (her language), Spanish (Mexican / Latin American and Spain), Brazilian Portuguese, German, French, Russian, Italian, Polish, Turkish, Korean, Chinese (simplified and traditional). Replies go out in the language of the person or channel she's answering. Feminine forms are used where the language has them, since the player is a woman. Expect quality to be best for Spanish, Portuguese, German and French, and somewhat weaker for the rest.

## Non-goals (for now)

- Voice chat or Discord.
- Translating text that isn't chat (quest text, item names).

## Anti-goals (a failure even if it "works")

- **Reading or writing the game's memory, or simulating keystrokes into WoW.** That's what Warden and the ToS go after. the player always presses Ctrl+V and Enter herself.
- Textbook or formal replies.
- A translation that quietly changes what she meant.

## Constraints

- WoW addons have no network or file access while playing, and SavedVariables only load on `/reload`.
- WoW: Forever runs on the modern Mainline client (interface 16001; `_forever_` folder; `GuildLingo_Forever.toc`), so Midnight's addon restrictions apply. **Inside dungeons and raids, chat text is a secret value that addons can't read.** There, incoming chat must come from the client's chat log (`LoggingChat`) instead of the pixel strip. The app merges both sources and drops duplicates.
- Forever has no realms. Names are "First Surname", so whisper targets and glossary names include the surname.
- Nothing outside the game can put text into it except the clipboard plus the player's own keypress.
- The game must run in **windowed or borderless fullscreen** so the overlay shows and the screen can be read.
- WoW chat messages max out at 255 characters.
- The model shares the 16 GB of video memory with the WoW client.

## Approaches considered

**Translation engine**

| | Approach | Verdict |
|---|---|---|
| **A** | Local model on the PC, plus an overlay app | **Chosen** |
| B | Cloud model | A later config switch if local quality disappoints |
| C | Addon-only dictionary | Ruled out: garbles slang and can't write natural replies |

**Sending replies**

| | Approach | Verdict |
|---|---|---|
| **A** | the player types `/tr …` in game; the addon reopens chat with the target filled in; the app puts the translation on the clipboard; the player presses Ctrl+V and Enter | **Chosen** |
| B | The app types into WoW with simulated keystrokes | Rejected for live realms (automation, account risk); at most an off-by-default switch for her private server |
| C | Route her text through a private custom channel so it lands in the chat log | Rejected: slower, and her text passes through Blizzard's servers |

## How it works

```
 WoW client                                   the test PC
 ┌──────────────────────────┐                 ┌────────────────────────────────┐
 │ GuildLingo addon         │  pixel strip    │ GuildLingo app (Python)        │
 │ - every chat line        │ ─────────────▶  │ - reads the strip ~30×/sec     │
 │ - the player's /tr text        │  (screen read)  │ - language detection           │
 │ - reopens chat box with  │                 │ - local model (Ollama)         │
 │   target (/g, /w Neto)   │                 │ - overlay strip over chat      │
 └──────────────────────────┘                 │ - puts replies on clipboard    │
          ▲                                   └────────────────────────────────┘
          └──── the player presses Ctrl+V, Enter ◀──── clipboard ◀───┘
```

### 1. In-game addon (Lua)

- **Pixel bridge (out of the game):** listens to every chat event and to the player's `/tr` commands. It encodes each item (sequence number, kind, channel, sender, UTF-8 text, checksum) as colored pixels in a small strip at a fixed screen corner, about 1–2 px tall, positioned in exact pixels regardless of UI scale. Long items span several frames. The chat log (`LoggingChat`) is kept as a backup source.
- **Commands:**
  - `/tr <English>` replies to the channel of the last translated message (guild → guild, whisper → whisper back).
  - `/trg`, `/trp`, `/trr` send to guild, party or raid.
  - `/trw <name> <English>` sends a whisper.
  - `/tr` with no text resends the last request ("try again").
  - `/gl` shows status and settings.
- After a `/tr` command, the addon **reopens the chat box with the target already filled in** (`/g `, `/w Neto `), so the player only has to press Ctrl+V.
- When the player's reply is longer than 255 characters, the addon notices when she sends part 1 and reopens the chat box for part 2.
- Standalone for now; it can become a the player's UI addon module later *(my call)*.

### 2. Desktop app (Python)

- **Screen reader:** captures just the strip region about 30 times a second (Windows Graphics Capture), decodes it, and checks checksums and sequence numbers so nothing is missed or doubled.
- **Item, spell and profession links** (`|cff…|H…|h[Name]|h|r`), raid icons and textures are protected: replaced with placeholders before translation and restored afterwards, so links survive intact.
- **Language detection** runs before the model is called:
  1. An offline detector (e.g. lingua) scores each line.
  2. Per-language lists of slang and gamer shorthand boost short lines.
  3. Lines too short or too ambiguous to call ("gg", "lol", a name) are skipped.
  4. The model confirms the language as a second check.
- **Incoming translation:** sends each foreign-language line to the model with the recent conversation from that channel and the glossary.
- **Overlay (compact strip):** a borderless, see-through strip the width of the chat frame, sitting directly on top of it. Each translated message gets one line, e.g. `[G] Chuyito: No way dude, I finally made it lol`, with the channel letter in its chat color. Lines fade like WoW chat. Clicking a line shows the original and slang notes. Clicks pass through to the game everywhere except on the text itself. **Visibility follows the chat frame** (the player's choice, 2026-12-01): when the player's UI addon or anything else hides or fades the chat frame, the overlay hides too, but newly translated lines still pop up briefly and fade, like WoW chat does while faded.
- **Outgoing:** on a `/tr` request the app **clears the clipboard right away**, so pasting too early pastes nothing. It then translates into the target's language, matching the tone of the conversation, and puts the result on the clipboard. The strip shows `→ Guild: <translation>`, then *Says back: "<English>"*, then **Ctrl+V ready**, with a soft sound.
- A config setting switches the model to a cloud service.

### 3. Low-impact and seamless behavior (v1)

- **Starts and stops with WoW.** The app watches for the WoW process. When WoW starts, it starts Ollama and loads the model. When WoW closes, it unloads the model, freeing all video memory, and goes idle. Nothing runs between play sessions.
- **Phrase memory.** Every translation is saved per language and context-free phrase (e.g. *"buenas"*, *"gracias"*, *"inv pls"*). Repeats are shown instantly without calling the model. Lines whose meaning depends on context still go to the model.
- **Only works when something changes.** The screen reader checks the strip's sequence number and decodes only when it changes. The overlay redraws only when a line arrives or fades.
- **Strip hidden from the player (her request):** (1) the addon shows the strip only while a chunk is being sent; (2) in the overlay plan, the app covers the strip with a tiny black always-on-top window and switches to window capture (Windows Graphics Capture), which reads WoW's own frame under the cover. Step (2) needs a feasibility test on the test PC first; if WoW: Forever can't be window-captured, (1) is the fallback.
- **Self-calibration.** At login, and whenever resolution or UI scale changes (`UI_SCALE_CHANGED` / `DISPLAY_SIZE_CHANGED`), the addon shows a short known pattern. The app finds it and learns the strip's position, scale and colors. the player never configures it.
- **Overlay follows the chat frame.** The addon sends the chat frame's position and size through the strip whenever they change. The overlay matches them, and it hides during loading screens, cinematics, and when WoW isn't the focused window.
- **Catch-up summary.** `/gl catchup` (or `/gl catchup 30` for minutes) shows a short English summary of what guild chat talked about while the player was away. It runs only on request, using the stored recent lines.
- **Tone tags.** When the literal meaning would mislead, the model adds a short tag: *(joking)*, *(teasing you)*, *(sarcastic)*, *(affectionate)*. This matters for Mexican banter, where friendly insults are common.

**Later (after v1 works):** guild roster names fed to the glossary automatically; slang notes that stop showing once a word has been seen a few times; translating only the Spanish part of mixed lines; a dot marking low-confidence lines, with alternatives on click.

**Your own model (later phase, off the critical path):**
- From v1, the app keeps a **local-only** log of translated lines: the original, the translation and the channel. It contains guildmates' messages, so it never leaves the PC and is excluded from anything shared.
- The expanded view of a line (click) gets a **"wrong"** button, plus an optional box to type the right meaning. That's the only extra step for the player, and it's optional.
- After about a month: build a training set of a few thousand pairs from the log. Fix flagged lines with the player's notes or a stronger model's help, and spot-check them. Fine-tune the base model with QLoRA (Unsloth) on the 16 GB graphics card, which takes a few hours. Then run it in the same bake-off as the stock models and keep whichever translates the guild better. Check the base model's license before sharing the result.

**Deliberately left out:** a second, smaller model for easy lines (phrase memory covers it); auto-typing on live realms.

### 4. Model

**Tested on the test PC (2026-12-01):** Ollama 0.40.19, settings `OLLAMA_CONTEXT_LENGTH=4096`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`.

| Model | VRAM | Slang in (with hints) | Reply out | With WoW open |
|---|---|---|---|---|
| qwen2.5:14b | ~9 GB | wrong without hints | stiff, wrong word (*arreglar*) | not tested |
| gemma3:12b | ~8 GB | correct | wrong (*"¡Repara!"*) | not tested |
| qwen3:14b | 9.3 GB | correct | correct (*"¿a qué hora?"*) | 100% GPU, but **camera hitches in WoW** (WoW is short on video memory) |
| **qwen3:8b** | **5.3 GB** | correct | small slip (*"¿qué hora?"*) that back-translation catches | **100% GPU, no hitches, ~83 FPS** |

- **Prompt style (Prompt Lab on the test PC, 2026-12-01):** plain-text answers, never JSON-constrained (JSON made both models fail on slang and run 4–20× slower). The model gets the original line plus a copy with slang replaced by its meaning. Tone tags are dropped: the model applied them almost at random.
- **Default: `qwen3:8b` with thinking off** (`think: false` in API calls). Prompts always include the slang hints from the glossary. Back-translation stays mandatory for replies.
- `qwen3:14b` is an option in settings, for when WoW isn't running or the player lowers WoW's texture quality.
- Every prompt is short (`num_ctx` 4096 is plenty).
- This testing also showed that the slang glossary in the prompt is what makes translations correct, not just the model size.

### 5. Glossary (editable text file)

Names never to translate (players, the guild, nicknames), guild terms and in-jokes, and reply preferences (e.g. feminine forms, how casual to be).

## Build order

1. **Pixel bridge with self-calibration:** the addon encodes chat and the app prints every line it decodes. Measure speed and accuracy at the player's resolution and UI scale.
2. Start/stop with WoW, and incoming translation with detection, context, glossary and phrase memory.
3. Compact overlay that follows the chat frame and hides when it should; tone tags.
4. The `/tr` flow: commands, reopening the chat box, clipboard, back-translation, splitting long messages.
5. `/gl catchup`.
6. Model bake-off across languages; prompt tuning.
7. Polish: slang notes, settings, cloud switch. Then the "later" list.
8. After about a month of play: fine-tune the player's own model from the local log and add it to the bake-off.

## Left to the builder

Exact pixel encoding, which capture library to use, overlay styling, prompt wording, and which model wins the bake-off.

## Open risks

- **Chat log in instances:** need to confirm the client still writes secret (instance) chat to `WoWChatLog.txt`, and how quickly. If it doesn't, translation inside dungeons and raids isn't possible with any addon-based approach.
- **Pixel decoding accuracy** with HDR, color filters, or overlays sitting on the strip. Step 1 tests this; the chat log is the fallback for incoming chat.
- **Korean and Chinese in WoW's chat box:** the client's font may not display them when the player replies in those languages. The overlay always shows them.
