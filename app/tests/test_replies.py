from guildlingo.glossary import Glossary
from guildlingo.messages import ChatMessage, ReplyRequest
from guildlingo.ollama import Translation
from guildlingo.replies import Replier, split_for_wow
from guildlingo.storage import ChatLog, PhraseMemory
from guildlingo.translator import Translator

LINK = "|cnIQ1:|Hitem:4234::::::::60:1488:::::::::|h[Heavy Leather]|h|r"


class FakeClipboard:
    def __init__(self):
        self.history = []

    def clear(self):
        self.history.append(None)

    def set(self, text):
        self.history.append(text)

    @property
    def text(self):
        return self.history[-1] if self.history else None


class FakeClient:
    def __init__(self, out="¡sí! ¿a qué hora? nomás reparo y voy", back="yes! what time? I'll just repair and go"):
        self.out, self.back, self.calls = out, back, []

    def translate_outgoing(self, english, lang, context, reply_as="woman", strict=False):
        self.calls.append(("out", english, lang, list(context), strict))
        return self.out(english, strict) if callable(self.out) else self.out

    def translate_incoming(self, text, lang_hint, hints, context, keep_names, strict=False, explained=None):
        self.calls.append(("in", text))
        if self.back is None:
            return None
        return Translation(lang_hint, self.back)


def make(tmp_path, client):
    t = Translator(client, Glossary.load(None), PhraseMemory(tmp_path / "p.json"), ChatLog(tmp_path / "log"))
    cb = FakeClipboard()
    return Replier(client, t, cb), t, cb


def test_split_utf8_255():
    text = ("ñañaña " * 60).strip()            # 6 chars but 9 bytes per word
    parts = split_for_wow(text)
    assert len(parts) > 1 and all(len(p.encode("utf-8")) <= 255 for p in parts)
    assert " ".join(parts) == text
    assert split_for_wow("hola") == ["hola"]


def test_split_keeps_links_whole():
    text = ("palabra " * 40) + LINK + (" fin" * 5)
    parts = split_for_wow(text)
    assert all(len(p.encode()) <= 255 for p in parts) and any(LINK in p for p in parts)


def test_reply_puts_first_part_on_clipboard(tmp_path):
    r, _, cb = make(tmp_path, FakeClient())
    res = r.handle_request(ReplyRequest("GUILD", "yes! what time? I need to repair first"))
    assert cb.history[0] is None                                  # cleared first
    assert cb.text == "¡sí! ¿a qué hora? nomás reparo y voy"
    assert res.parts == [cb.text] and res.back.startswith("yes! what time") and res.error is None


def test_clipboard_cleared_immediately(tmp_path):
    r, _, cb = make(tmp_path, FakeClient(out=None))
    r.handle_request(ReplyRequest("GUILD", "hi"))
    assert cb.history == [None]


def test_next_part_after_own_line(tmp_path):
    long_es = ("vamos a la banda " * 30).strip()
    r, _, cb = make(tmp_path, FakeClient(out=long_es))
    res = r.handle_request(ReplyRequest("PARTY", "let's go to the raid " * 30))
    assert len(res.parts) >= 2 and cb.text == res.parts[0]
    nxt = r.on_own_line(ChatMessage("PARTY", "Ana Torres", res.parts[0]))
    assert nxt.part_index == 1 and cb.text == res.parts[1]
    assert r.on_own_line(ChatMessage("GUILD", "Ana Torres", res.parts[1])) is None   # wrong channel


def test_echo_retry_then_give_up(tmp_path):
    c = FakeClient(out=lambda english, strict: english)
    r, _, cb = make(tmp_path, c)
    res = r.handle_request(ReplyRequest("GUILD", "see you tomorrow"))
    assert [x[4] for x in c.calls if x[0] == "out"] == [False, True]
    assert res.error and cb.history == [None]


def test_reply_when_offline(tmp_path):
    r, _, cb = make(tmp_path, FakeClient(out=None))
    res = r.handle_request(ReplyRequest("GUILD", "hi all"))
    assert res.error and "Ollama" in res.error and cb.history == [None]


def test_language_follows_channel(tmp_path):
    c = FakeClient()
    r, t, _ = make(tmp_path, c)
    t.handle(ChatMessage("PARTY", "Joao Silva", "vlw mano, bora fazer a dungeon depois"))
    r.handle_request(ReplyRequest("PARTY", "sure, let's go"))
    r.handle_request(ReplyRequest("GUILD", "hello"))
    outs = [x for x in c.calls if x[0] == "out"]
    assert outs[0][2] == "pt" and outs[1][2] == "es"


def test_whisper_uses_whisperer_language_and_context(tmp_path):
    c = FakeClient()
    r, t, _ = make(tmp_path, c)
    t.handle(ChatMessage("WHISPER", "Neto Rivera", "oye, ¿vienes a la banda hoy?"))
    r.handle_request(ReplyRequest("WHISPER:Neto Rivera", "yes, see you there"))
    out = [x for x in c.calls if x[0] == "out"][0]
    assert out[2] == "es" and any("Neto Rivera" in line for line in out[3])


def test_links_kept_in_reply(tmp_path):
    c = FakeClient(out=lambda english, strict: english.replace("selling", "vendo").replace("cheap", "barato"))
    r, _, cb = make(tmp_path, c)
    r.handle_request(ReplyRequest("GUILD", f"selling {LINK} cheap"))
    assert cb.text == f"vendo {LINK} barato"
