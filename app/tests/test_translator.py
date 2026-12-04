import json

from guildlingo.glossary import Glossary
from guildlingo.messages import ChatMessage
from guildlingo.ollama import Translation
from guildlingo.storage import ChatLog, PhraseMemory
from guildlingo.translator import Translator

LINK = "|cffffd000|Henchant:13939|h[Enchanting: Enchant Bracer - Greater Strength]|h|r"


class FakeClient:
    def __init__(self, result=None, echo=False):
        self.calls, self.result, self.echo = [], result, echo

    def translate_incoming(self, text, lang_hint, hints, context, keep_names, strict=False, explained=None):
        self.calls.append(dict(explained=explained, text=text, lang=lang_hint, hints=hints, context=list(context), names=keep_names))
        if self.echo:
            return Translation("es", text.replace("vendo", "selling").replace("barato", "cheap")
                               .replace(", mp", ", whisper me"), None)
        return self.result


def make(tmp_path, client):
    return Translator(client, Glossary.load(None), PhraseMemory(tmp_path / "phrases.json"), ChatLog(tmp_path / "log"))


ES = Translation("es", "No way dude, I finally made it lol", "joking")


def test_own_lines_skipped(tmp_path):
    c = FakeClient(ES)
    t = make(tmp_path, c)
    assert t.handle(ChatMessage("WHISPER_INFORM", "Ana Torres", "nmms wey ya llegue alv")) is None
    t.set_own_name("Ana Torres")
    assert t.handle(ChatMessage("GUILD", "ana torres", "nmms wey ya llegue alv")) is None
    assert c.calls == []


def test_english_skipped(tmp_path):
    c = FakeClient(ES)
    assert make(tmp_path, c).handle(ChatMessage("CHANNEL:Trade", "Fakz Fakecast", "LF enchanter with Enchant 2H Weapon - Lesser Strength")) is None
    assert c.calls == []


def test_spanish_translated_and_logged(tmp_path):
    c = FakeClient(ES)
    r = make(tmp_path, c).handle(ChatMessage("GUILD", "Chuyito Ramos", "nmms wey ya llegue alv"))
    assert r.english == ES.english and r.lang == "es" and r.source == "model"
    assert any(h.startswith("nmms =") for h in c.calls[0]["hints"])
    lines = [json.loads(l) for f in (tmp_path / "log").glob("*.jsonl") for l in f.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 1 and set(lines[0]) == {"time", "channel", "sender", "lang", "original", "english", "tone"}


def test_memory_hit_skips_model(tmp_path):
    c = FakeClient(Translation("es", "Good evening everyone", None))
    t = make(tmp_path, c)
    a = t.handle(ChatMessage("GUILD", "A B", "buenas noches a todos"))
    b = t.handle(ChatMessage("GUILD", "C D", "Buenas noches a todos!"))
    assert len(c.calls) == 1 and a.source == "model" and b.source == "memory" and b.english == "Good evening everyone"


def test_memory_persists(tmp_path):
    c = FakeClient(Translation("es", "Good evening everyone", None))
    t = make(tmp_path, c)
    t.handle(ChatMessage("GUILD", "A B", "buenas noches a todos"))
    t.close()
    c2 = FakeClient(ES)
    assert make(tmp_path, c2).handle(ChatMessage("GUILD", "A B", "buenas noches a todos")).source == "memory"


def test_laugh_only_no_model(tmp_path):
    c = FakeClient(ES)
    r = make(tmp_path, c).handle(ChatMessage("GUILD", "A B", "jajajaja"))
    assert r.english == "(laughing)" and r.source == "laugh" and c.calls == []


def test_links_survive_translation(tmp_path):
    c = FakeClient(echo=True)
    r = make(tmp_path, c).handle(ChatMessage("CHANNEL:Trade", "Kiko Paz", f"vendo {LINK} muy barato, mp"))
    assert "⟦1⟧" in c.calls[0]["text"] and LINK not in c.calls[0]["text"]
    assert LINK in r.english and "selling" in r.english


def test_context_passed(tmp_path):
    c = FakeClient(ES)
    t = make(tmp_path, c)
    t.handle(ChatMessage("GUILD", "A B", "oye quien va a la banda hoy"))
    t.handle(ChatMessage("CHANNEL:Trade", "X Y", "LF tank for dungeon please"))
    t.handle(ChatMessage("GUILD", "C D", "yo voy, nomás reparo"))
    t.handle(ChatMessage("GUILD", "E F", "nmms wey ya llegue alv"))
    ctx = c.calls[-1]["context"]
    assert ctx == ["A B: oye quien va a la banda hoy", "C D: yo voy, nomás reparo"]


def test_model_says_english_is_dropped(tmp_path):
    c = FakeClient(Translation("en", "same", None))
    assert make(tmp_path, c).handle(ChatMessage("GUILD", "A B", "nmms wey ya llegue alv")) is None


def test_translator_survives_ollama_down(tmp_path):
    c = FakeClient(None)
    t = make(tmp_path, c)
    assert t.handle(ChatMessage("GUILD", "A B", "nmms wey ya llegue alv")) is None
    c.result = ES
    assert t.handle(ChatMessage("GUILD", "A B", "nmms wey ya llegue alv")).english == ES.english


def test_test_mode_translates_own_lines(tmp_path):
    c = FakeClient(ES)
    t = Translator(c, Glossary.load(None), PhraseMemory(tmp_path / "p.json"), ChatLog(tmp_path / "log"),
                   translate_own=True)
    t.set_own_name("Ana Torres")
    assert t.handle(ChatMessage("WHISPER", "Ana Torres", "nmms wey ya llegue alv")) is not None
    assert t.handle(ChatMessage("WHISPER_INFORM", "Ana Torres", "nmms wey ya llegue alv")) is None  # the echo stays skipped


class EchoThenGood:
    def __init__(self):
        self.calls = []

    def translate_incoming(self, text, lang_hint, hints, context, keep_names, strict=False, explained=None):
        self.calls.append(strict)
        return Translation("es", text if not strict else "No way dude, I finally made it lol", "joking")


def test_echo_is_retried_strictly_and_not_stored(tmp_path):
    c = EchoThenGood()
    t = make(tmp_path, c)
    r = t.handle(ChatMessage("GUILD", "A B", "nmms wey ya llegue alv"))
    assert c.calls == [False, True] and r.english == "No way dude, I finally made it lol"


def test_echo_twice_gives_nothing_and_is_not_remembered(tmp_path):
    class AlwaysEcho(EchoThenGood):
        def translate_incoming(self, text, *a, strict=False, explained=None, **k):
            self.calls.append(strict)
            return Translation("es", text, None)
    c = AlwaysEcho()
    t = make(tmp_path, c)
    assert t.handle(ChatMessage("GUILD", "A B", "nmms wey ya llegue alv")) is None
    assert t.memory.get("es", "nmms wey ya llegue alv") is None


def test_echoes_purged_from_saved_memory(tmp_path):
    import json
    p = tmp_path / "phrases.json"
    p.write_text(json.dumps({"es|nmms wey ya llegue alv": "nmms wey ya llegue alv", "es|hola": "hi"}), encoding="utf-8")
    m = PhraseMemory(p)
    assert m.get("es", "nmms wey ya llegue alv") is None and m.get("es", "hola") == "hi"


def test_censored_placeholder_skipped(tmp_path):
    c = FakeClient(ES)
    msg = ChatMessage("WHISPER", "A B", "|cffffff00Message from A B is potentially inappropriate.|Hcensoredmessage:4912|h |W[Show Message]|w|h|r")
    assert make(tmp_path, c).handle(msg) is None and c.calls == []


def test_link_line_with_few_spanish_words(tmp_path):
    c = FakeClient(echo=True)
    r = make(tmp_path, c).handle(ChatMessage("WHISPER", "A B", "vendo esto barato, mp|cnIQ1:|Hitem:4234::::::::60:1488:::::::::|h[Heavy Leather]|h|r"))
    assert r is not None and "|Hitem:4234" in r.english


def test_slang_left_untranslated_is_retried(tmp_path):
    class HalfThenGood:
        def __init__(self):
            self.calls = []

        def translate_incoming(self, text, lang_hint, hints, context, keep_names, strict=False, explained=None):
            self.calls.append((text, strict, explained))
            return Translation("es", "No way dude, I'm here lol" if strict else "nmms wey I'm here alv", "joking")
    c = HalfThenGood()
    r = make(tmp_path, c).handle(ChatMessage("WHISPER", "A B", "nmms wey ya llegue alv"))
    assert r.english == "No way dude, I'm here lol"
    assert c.calls[0][0] == "nmms wey ya llegue alv" and c.calls[0][2] == "no way! dude ya llegue lol"
    assert c.calls[1][1] is True


def test_leaked_glosses_removed(tmp_path):
    c = FakeClient(Translation("es", "nmms (no way!) wey (dude) I'm here", None))
    r = make(tmp_path, c).handle(ChatMessage("WHISPER", "A B", "ya llegue a la mazmorra"))
    assert "(no way!)" not in r.english and "(dude)" not in r.english
