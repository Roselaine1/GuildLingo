# GuildLingo Live Translation (console) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every foreign-language chat line that comes over the pixel bridge gets translated into English by the player's local model and printed under the original in the console, within about a second. Links stay intact, the player's own lines are skipped, and the model loads and unloads with WoW.

**Architecture:** `live.py` runs the existing `BridgeLoop`. Each `ChatMessage` goes through `Translator.handle()`, which:
1. drops the player's own lines and English lines,
2. protects links and icons,
3. answers from the phrase memory when it can, otherwise asks Ollama with the slang glossary and the channel's recent lines,
4. restores the links and logs the pair locally.

Ollama is called over its local HTTP API with only the standard library.

**Tech Stack:** Python 3.11+ standard library (urllib, json), numpy (already present), Ollama 0.40 (`qwen3:8b`, `think: false`). No new pip dependencies. A heavy language-ID package was ruled out: the player runs Python 3.15, where wheels may lag, and the model double-checks the language anyway.

**Spec:** `docs/superpowers/specs/2026-12-01-guildlingo-design.md`, sections "2. Desktop app" (language detection, incoming translation), "3. Low-impact and seamless behavior" (start/stop with WoW, phrase memory, tone tags), "4. Model" and "Your own model" (local log). The overlay, `/tr` replies and catch-up are later plans.

## Global Constraints

- Ollama endpoint: `http://127.0.0.1:11434`. Model: `qwen3:8b` by default, overridable in `settings.json`. Every request sends `"think": false`, `"stream": false`, `"options": {"num_ctx": 4096, "temperature": 0.2}`, and `"keep_alive": "30m"`.
- the test PC already has `OLLAMA_CONTEXT_LENGTH=4096`, `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0` set. Don't change them.
- Data folder: `%APPDATA%\GuildLingo\` on Windows, or `~/.guildlingo/` elsewhere. It holds `settings.json`, `glossary.json`, `phrases.json` and `log/YYYY-MM-DD.jsonl`. The log contains guildmates' messages and is never uploaded or shared.
- Bridge protocol is unchanged, except for one new message kind: `I \x1f <player full name>` (identity), sent by the addon at `PLAYER_LOGIN` right after calibration.
- WoW link and escape patterns that must survive exactly:
  - links: `|c<8 hex>|H…|h[…]|h|r`, and `|cnIQ<n>:|H…|h[…]|h|r` (seen on the player's client)
  - textures: `|T…|t`
  - raid icons: `{rt1}`–`{rt8}` and `{star}`, `{circle}`, `{diamond}`, `{triangle}`, `{moon}`, `{square}`, `{cross}`, `{x}`, `{skull}`
- Forever names are "First Surname". Compare names whole and case-insensitively.
- Console output for a translated line, printed under the original line:
  `           → <English> (<lang>[, <tone>])`
  The arrow is indented under the message text.

## Review Focus

1. **A Trade line with item links mixed with Spanish**, e.g. `vendo |cffffd000|Henchant:13939|h[Enchanting: Enchant Bracer]|h|r barato`. The link comes back byte-identical, and only "vendo … barato" is translated. (Task 1 `test_link_roundtrip_in_translation`, Task 4 `test_links_survive_translation`.)
2. **Short or ambiguous lines** ("gg", "ty", "lol", "jaja", a player's name, "inv"). These aren't sent to the model, except that "jaja"/"xd"-only lines get a canned English reply with no model call. (Task 2 `test_short_lines_skipped`.)
3. **Ollama not running, or slow (cold load ~5 s).** The app prints one warning, keeps reading chat, and retries later. It never crashes or blocks the bridge for more than the timeout. (Task 3 `test_ollama_down_returns_none`, Task 4 `test_translator_survives_ollama_down`.)
4. **the player's own messages** (`WHISPER_INFORM`, their own guild/say lines) and English lines are never translated, even if the model calls them Spanish. (Task 4 `test_own_lines_skipped`.)
5. **The model returns junk:** not JSON, extra prose, or an empty translation. This is treated as no translation, and nothing junk-like is printed. (Task 3 `test_bad_json_returns_none`.)

---

### Task 1: Protect and restore links, icons and textures

**Files:**
- Create: `app/guildlingo/textclean.py`
- Test: `app/tests/test_textclean.py`

**Interfaces:**
- Produces:
  - `protect(text: str) -> tuple[str, list[str]]`: replaces each link, texture and raid icon with `⟦n⟧` (n = 1-based) and returns the original pieces.
  - `restore(text: str, pieces: list[str]) -> str`: puts the pieces back. If the model dropped a placeholder, the missing pieces are appended at the end so nothing is lost.
  - `visible_text(text: str) -> str`: the text as WoW shows it, with links reduced to `[Name]`. Used for language detection.

- [ ] **Step 1: Write failing tests**, using real lines from the player's screenshot:

```python
from guildlingo.textclean import protect, restore, visible_text

L1 = "|cffffd000|Henchant:13939|h[Enchanting: Enchant Bracer - Greater Strength]|h|r"
L2 = "|cnIQ1:|Hitem:279959::::::::60:1490:::::::::|h[Loom]|h|r"

def test_protect_and_restore_roundtrip():
    s = f"vendo {L1} y {L2} {{rt8}} |TInterface\\Icons\\X:0|t barato"
    clean, pieces = protect(s)
    assert clean == "vendo ⟦1⟧ y ⟦2⟧ ⟦3⟧ ⟦4⟧ barato"
    assert restore(clean, pieces) == s

def test_link_roundtrip_in_translation():
    clean, pieces = protect(f"vendo {L1} barato")
    assert restore("selling ⟦1⟧ cheap", pieces) == f"selling {L1} cheap"

def test_missing_placeholder_appended():
    clean, pieces = protect(f"vendo {L1}")
    assert restore("selling", pieces) == f"selling {L1}"

def test_visible_text():
    assert visible_text(f"LFW {L1}") == "LFW [Enchanting: Enchant Bracer - Greater Strength]"
```

- [ ] **Step 2:** Run `cd app && python3 -m pytest tests/test_textclean.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** with one compiled regex: link `\|c(?:[0-9a-fA-F]{8}|nIQ\d+:)\|H.*?\|h\[.*?\]\|h\|r`, texture `\|T.*?\|t`, raid icons `\{(?:rt[1-8]|star|circle|diamond|triangle|moon|square|cross|x|skull)\}` (case-insensitive).
- [ ] **Step 4:** Rerun. Expected: 4 passed.
- [ ] **Step 5: Commit** `feat(app): protect WoW links and icons around translation`.

---

### Task 2: Language guess and glossary

**Files:**
- Create: `app/guildlingo/langguess.py`, `app/guildlingo/glossary.py`, `app/guildlingo/data/default_glossary.json`
- Test: `app/tests/test_langguess.py`, `app/tests/test_glossary.py`

**Interfaces:**
- Produces:
  - `langguess.guess(text: str) -> str | None`: returns an ISO code (`es pt de fr it pl tr ru ko zh`), `"en"`, or None when unsure. Short lines are None.
  - `langguess.LAUGH_ONLY: re.Pattern`: matches lines that are only laughter or emoticons (`jaja+`, `jsjs+`, `kkk+`, `xd+`, `haha+`, `ahah+`, `mdr`, `ххх`, `ㅋㅋ+`, `哈哈+`, and runs of those).
  - `glossary.Glossary.load(path: Path | None) -> Glossary`, merging the user file over the defaults.
  - `Glossary.hints(text: str, lang: str) -> list[str]`: returns `"term = meaning"` for each glossary term that appears as a whole word in the text.
  - `Glossary.keep_names: set[str]`: names that are never translated.

- [ ] **Step 1: Write failing tests:**

```python
from guildlingo.langguess import guess, LAUGH_ONLY

def test_spanish_slang(): assert guess("nmms wey ya llegue alv") == "es"
def test_spanish_plain(): assert guess("espérenme tantito, ahorita vengo") == "es"
def test_portuguese(): assert guess("vlw mano, bora fazer a dungeon depois") == "pt"
def test_german(): assert guess("kann jemand mir bitte helfen, ich bin neu hier") == "de"
def test_russian(): assert guess("кто идет в рейд сегодня") == "ru"
def test_korean(): assert guess("오늘 레이드 가실 분") == "ko"
def test_english(): assert guess("LF enchanter with Enchant 2H Weapon - Lesser Strength") == "en"
def test_english_with_link_text(): assert guess("Enchanter LFW [Enchanting: Enchant Bracer]") == "en"
def test_short_lines_skipped():
    for s in ["gg", "ty", "lol", "inv", "Ana Torres", "ok", "+1"]:
        assert guess(s) is None
def test_laugh_only():
    assert LAUGH_ONLY.fullmatch("jajajaja xD")
    assert not LAUGH_ONLY.fullmatch("jaja que paso")
```

```python
from guildlingo.glossary import Glossary

def test_default_hints():
    g = Glossary.load(None)
    h = g.hints("nmms wey ya llegue alv", "es")
    assert any(x.startswith("nmms =") for x in h) and any(x.startswith("alv =") for x in h)

def test_user_file_overrides(tmp_path):
    p = tmp_path / "glossary.json"
    p.write_text('{"keep_names": ["Chuy"], "es": {"wey": "buddy"}}', encoding="utf-8")
    g = Glossary.load(p)
    assert "wey = buddy" in g.hints("ya wey", "es") and "Chuy" in g.keep_names
```

- [ ] **Step 2:** Run `python3 -m pytest tests/test_langguess.py tests/test_glossary.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `guess`: run `visible_text` first and drop bracketed link names.
    - Script check: Cyrillic → ru, Hangul → ko, CJK → zh.
    - Latin text: score each language as (count of its common words and slang found) + 2 × its distinctive letters (es `ñ¿¡`, pt `ãõç`, de `ßäöü`, fr `çœêèà`, pl `ąęłńśźż`, tr `ğış`). The word lists, about 60 words per language including gamer shorthand, live in `langguess.py`.
    - Fewer than 2 words, or best score < 2 → None. English wins ties.
  - `default_glossary.json`: Mexican/LatAm Spanish slang at minimum: nmms, nmames, wey/we, alv, ntp, ps, k/q, x, xq, pq, tqm, neta, chido, chale, órale, ahorita, tantito, simón, nel, mames, verga, pedo, cabrón, morro, carnal, compa, jalar, rifar, mp. Plus WoW shorthand shared across languages (inv, lf, lfm, wts, wtb, dg, mazmorra, banda) and starter lists for pt (vlw, blz, kkk, mano, bora, tmj), de (kp, bb, gn8) and fr (mdr, ptdr, jsp, stp).
- [ ] **Step 4:** Rerun. Expected: all pass.
- [ ] **Step 5: Commit** `feat(app): offline language guess and slang glossary`.

---

### Task 3: Ollama client

**Files:**
- Create: `app/guildlingo/ollama.py`
- Test: `app/tests/test_ollama.py`

**Interfaces:**
- Produces:
  - `@dataclass Translation(lang: str, english: str, tone: str | None)`
  - `class OllamaClient(base_url: str = "http://127.0.0.1:11434", model: str = "qwen3:8b", timeout: float = 20.0, post=None)`. `post(url, payload_dict, timeout) -> dict` is injectable for tests; it defaults to urllib.
  - `OllamaClient.translate_incoming(text: str, lang_hint: str, hints: list[str], context: list[str], keep_names: set[str]) -> Translation | None`
  - `OllamaClient.warm()` loads the model (`/api/generate` with an empty prompt and `keep_alive: "30m"`). `OllamaClient.unload()` sends `keep_alive: 0`. Both are best effort and never raise.

- [ ] **Step 1: Write failing tests** with a fake `post`:
  - `test_request_shape`: the payload has `model == "qwen3:8b"`, `think is False`, `stream is False`, `options.num_ctx == 4096`, and a `format` JSON schema with required `lang`, `english`, `tone`. The system prompt contains each hint line and each keep-name. The user message contains the context lines, then `Translate: <text>`.
  - `test_parses_reply`: a fake returns `{"message": {"content": "{\"lang\":\"es\",\"english\":\"No way dude, I finally made it lol\",\"tone\":\"joking\"}"}}` → `Translation("es", "No way dude, I finally made it lol", "joking")`.
  - `test_bad_json_returns_none`: content `"Sure! Here's the translation: ..."` → None. Content with an empty `english` → None.
  - `test_ollama_down_returns_none`: the fake raises `URLError` → None, and `client.down_since` is set.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement** with `/api/chat`. System prompt (exact wording is the builder's call), which must include:
  - "You translate World of Warcraft chat into natural, casual English."
  - Keep `⟦n⟧` placeholders exactly where they belong, and never translate names.
  - Gamer shorthand stays (lf, wts, inv).
  - `lang` is the ISO code of the original.
  - `tone` is one of `joking`, `teasing you`, `sarcastic`, `affectionate`, `angry`, or null, and is set only when a literal reading would mislead.
  - The slang hints and keep-names.

  `tone` must be null unless it is one of the allowed values.
- [ ] **Step 4:** Rerun. Expected: pass.
- [ ] **Step 5: Commit** `feat(app): Ollama client for incoming translation`.

---

### Task 4: Translator: filtering, phrase memory, context, local log

**Files:**
- Create: `app/guildlingo/translator.py`, `app/guildlingo/storage.py`
- Modify: `app/guildlingo/messages.py` (add `Identity(name: str)`, kind `I`; `decode_message` returns it)
- Test: `app/tests/test_translator.py`, plus an `Identity` roundtrip test in `app/tests/test_messages.py`

**Interfaces:**
- Consumes: Tasks 1–3, plus `ChatMessage` and `Identity`.
- Produces:
  - `storage.data_dir() -> Path`: creates the folder if needed.
  - `storage.PhraseMemory(path)` with `get(lang, text) -> str | None` and `put(lang, text, english)`. The key is lowercased, punctuation-stripped and space-collapsed text. Only lines of ≤ 6 words with no `⟦` placeholder are stored. Saved to disk at most every 30 s and on close.
  - `storage.ChatLog(dir)` with `write(record: dict)`, appending JSON lines to `log/YYYY-MM-DD.jsonl`.
  - `@dataclass Result(msg: ChatMessage, lang: str, english: str, tone: str | None, source: str)`, where `source` is `"model"`, `"memory"` or `"laugh"`.
  - `class Translator(client, glossary, memory, log, own_name: str | None = None)`
    - `set_own_name(name)`
    - `handle(msg: ChatMessage) -> Result | None`
    - keeps the last 8 lines per channel as `"Sender: text"` for context

- [ ] **Step 1: Write failing tests** with a fake client that records its calls:
  - `test_own_lines_skipped`: `WHISPER_INFORM` is always skipped. With `set_own_name("Ana Torres")`, a GUILD line from `"ana torres"` is skipped too. The fake is never called.
  - `test_english_skipped`: the English Trade line → None, with no call.
  - `test_spanish_translated_and_logged`: the Chuyito line → a Result with `source == "model"`. The log gets one record with keys `{"time","channel","sender","lang","original","english","tone"}`.
  - `test_memory_hit_skips_model`: the same short line twice gives 1 model call, and the second result has `source == "memory"`.
  - `test_laugh_only_no_model`: `"jajajaja"` → `Result(english="(laughing)", source="laugh")`, with no call.
  - `test_links_survive_translation`: the fake echoes the placeholders. The result's english contains the original link bytes.
  - `test_context_passed`: the third Spanish guild line's call has the previous two guild lines as context, and no Trade lines.
  - `test_model_says_english_is_dropped`: the fake returns `lang == "en"` → None.
  - `test_translator_survives_ollama_down`: the fake returns None → `handle` returns None, and the next call still works.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** The `handle` order is:
  1. own or `WHISPER_INFORM` → None
  2. `protect`
  3. if the visible text fully matches `LAUGH_ONLY` → laugh result
  4. `guess(visible)` is None or `"en"` → None
  5. memory lookup
  6. client call with `hints = glossary.hints(...)` and context
  7. a returned `lang == "en"` → None
  8. `restore`, update memory, log, and push the line into context

  Context is updated with the original line in every case, even when the line is skipped.
- [ ] **Step 4:** Rerun. Expected: pass.
- [ ] **Step 5: Commit** `feat(app): translator with filtering, phrase memory, context and local log`.

---

### Task 5: Addon identity message, live console app, start/stop with WoW

**Files:**
- Modify: `addon/GuildLingo/Core.lua` (on `PLAYER_LOGIN`, after calibration, `Core.Enqueue("I", { full player name })`, using `UnitName("player")`, plus a surname from `UnitFullName` if Forever returns one. Bump both TOCs to 0.2.0.)
- Modify: `addon/tests/wow_stubs.lua` (`UnitName`/`UnitFullName` returning `"Ana", "Torres"`), `addon/tests/test_core.lua`
- Create: `app/guildlingo/live.py`, `Start GuildLingo.bat`
- Test: `app/tests/test_live.py`

**Interfaces:**
- Consumes: `BridgeLoop` (bridge_test.py), `Translator`, `OllamaClient`, `Identity`.
- Produces:
  - `live.LiveApp(loop, translator, client, out=print, clock=time.monotonic)` with `step()`.
    - Chat lines print exactly as `bridge_test` prints them.
    - A Result prints on the next line as `"           → {english} ({lang}{', ' + tone if tone else ''})"`.
    - When the loop status goes from "waiting for WoW" to anything else, it calls `client.warm()` once.
    - After 60 s continuously in "waiting for WoW", it calls `client.unload()` once.
    - When the client reports down, it prints `-- translator offline (is Ollama running?)` once until it recovers.
  - `python -m guildlingo.live` is launched by `Start GuildLingo.bat`, which works like the bridge launcher.

- [ ] **Step 1: Write failing tests.**
  - Lua (`test_core.lua`): after `PLAYER_LOGIN` and draining the queue, the queued messages include `Bridge.EncodeMessage("I", {"Ana Torres"})`.
  - Python, with a fake loop, translator and client:
    - `test_identity_sets_own_name`
    - `test_prints_translation_under_line`
    - `test_warm_on_wow_found_and_unload_after_60s` (fake clock)
    - `test_offline_warning_once`
- [ ] **Step 2:** Run `luajit addon/tests/test_core.lua; cd app && python3 -m pytest tests/test_live.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** The translator runs on a single worker thread with a queue, so a slow model never stalls the 30 Hz bridge loop. `step()` prints any finished results in arrival order.
- [ ] **Step 4:** Run all suites (`cd app && python3 -m pytest -q`, both Lua tests). Expected: all pass.
- [ ] **Step 5: Manual check on the test PC.**
  1. Replace the addon, `/reload`, and double-click `Start GuildLingo.bat`.
  2. Whisper yourself `nmms wey ya llegue alv`. Expected: no translation, because it's your own line.
  3. Have a guildie (or an alt) say it in guild. Expected: `→ No way dude, I finally made it lol (es, joking)` or similar, within about 1–2 s.
  4. Check that English Trade spam gets no arrow line, and that a Spanish Trade line with an item link keeps the link text exactly.
  5. Quit WoW, wait 60 s, then run `ollama ps`. Expected: no model loaded.
- [ ] **Step 6: Commit** `feat: live console translation with start/stop on WoW; v0.2.0`.

---

### Task 6: Hide the strip when there's nothing to send

the player asked for the strip to be hidden. The full cover (a black window over the strip, plus window capture that sees under it) is the first task of the overlay plan. This task does the part that needs only the addon.

**Files:**
- Modify: `addon/GuildLingo/Core.lua`, `addon/tests/test_core.lua`, `addon/tests/wow_stubs.lua` (frame `Hide()`/`IsShown()`)

**Interfaces:**
- Produces: `Core.strip` is shown only while a chunk is on screen. `Tick` hides it once the queue is empty and the last chunk has been up for `Bridge.HOLD`.

- [ ] **Step 1: Write failing Lua tests:**
  - `strip hidden when idle`: after draining the queue and one more Tick at least HOLD later, `Core.strip.shown == false`.
  - `strip shown while sending`: `Enqueue`, then `Tick` → shown, and the chunk is drawn.
  - `burst stays shown`: during the 30-message burst test, the strip is never hidden between chunks.
- [ ] **Step 2:** Run `luajit addon/tests/test_core.lua`. Expected: FAIL.
- [ ] **Step 3: Implement.** Show before drawing. In `Tick`, when `head > tail` and `now - lastDraw >= HOLD`, hide. The strip starts hidden.
- [ ] **Step 4:** Run the Lua tests, plus the Python `test_reconnects_instantly_after_loading_screen` (the app reuses the last geometry when the strip reappears). Expected: pass.
- [ ] **Step 5: Commit** `feat(addon): show the strip only while sending`.
