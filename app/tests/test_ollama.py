import json
from urllib.error import URLError

from guildlingo.ollama import OllamaClient, Translation


class FakePost:
    def __init__(self, reply=None, exc=None):
        self.calls, self.reply, self.exc = [], reply, exc

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload))
        if self.exc:
            raise self.exc
        return self.reply


def reply(obj):
    return {"message": {"content": json.dumps(obj) if not isinstance(obj, str) else obj}}


def text_reply(t):
    return {"message": {"content": t}}


def test_request_shape():
    post = FakePost(text_reply("No way dude, I'm here lol"))
    c = OllamaClient(post=post)
    c.translate_incoming("nmms wey ya llegue alv", "es", ["nmms = no way"], ["Lupita Ruiz: ya casi"], {"Chuy"},
                         explained="no way! dude ya llegue lol")
    url, p = post.calls[0]
    assert url.endswith("/api/chat")
    assert p["model"] == "qwen3:8b" and p["think"] is False and p["stream"] is False and "format" not in p
    assert p["options"]["num_ctx"] == 4096
    system, user = p["messages"][0]["content"], p["messages"][-1]["content"]
    assert "Chuy" in system
    assert "Lupita Ruiz: ya casi" in user and "nmms = no way" in user
    assert "Original: nmms wey ya llegue alv" in user and "slang explained: no way! dude ya llegue lol" in user


def test_parses_plain_reply():
    t = OllamaClient(post=FakePost(text_reply("No way, dude, I finally made it lol"))).translate_incoming(
        "nmms wey ya llegue alv", "es", [], [], set())
    assert t == Translation("es", "No way, dude, I finally made it lol", None)


def test_cleans_model_junk():
    for raw, want in [
        ("Someone for a dungeon? we're missing a healer /no_think", "Someone for a dungeon? we're missing a healer"),
        ("Translation:\nNo way, dude I'm here, screw it [joking]", "No way, dude I'm here, screw it"),
        ('"Selling ⟦1⟧ cheap, DM me" [teasing]', "Selling ⟦1⟧ cheap, DM me"),
    ]:
        t = OllamaClient(post=FakePost(text_reply(raw))).translate_incoming("x y z", "es", [], [], set())
        assert t.english == want, raw


def test_empty_reply_returns_none():
    assert OllamaClient(post=FakePost(text_reply("  "))).translate_incoming("hola amigos", "es", [], [], set()) is None


def test_ollama_down_returns_none():
    c = OllamaClient(post=FakePost(exc=URLError("refused")))
    assert c.translate_incoming("hola amigos", "es", [], [], set()) is None
    assert c.down_since is not None


def test_recovers_after_down():
    post = FakePost(exc=URLError("refused"))
    c = OllamaClient(post=post)
    c.translate_incoming("hola amigos", "es", [], [], set())
    post.exc, post.reply = None, text_reply("hi friends")
    assert c.translate_incoming("hola amigos", "es", [], [], set()).english == "hi friends"
    assert c.down_since is None


def test_warm_and_unload_never_raise():
    c = OllamaClient(post=FakePost(exc=URLError("refused")))
    c.warm(); c.unload()
    post = FakePost(reply={})
    c = OllamaClient(post=post)
    c.warm(); c.unload()
    assert post.calls[0][1]["keep_alive"] == "30m" and post.calls[1][1]["keep_alive"] == 0


def test_strict_retry_prompt():
    post = FakePost(text_reply("hi"))
    OllamaClient(post=post).translate_incoming("nmms wey", "es", ["nmms = no way"], [], set(), strict=True)
    user = post.calls[0][1]["messages"][-1]["content"]
    assert "nmms = no way" in user and "must be in English" in user


def test_outgoing_prompt():
    post = FakePost(text_reply("¡sí! ¿a qué hora? nomás reparo y voy"))
    out = OllamaClient(post=post).translate_outgoing("yes! what time? I need to repair first", "es",
                                                     ["Luis Vega: ¿vienes a la banda?"], reply_as="woman")
    assert out == "¡sí! ¿a qué hora? nomás reparo y voy"
    system, user = post.calls[0][1]["messages"][0]["content"], post.calls[0][1]["messages"][-1]["content"]
    assert "Mexican Spanish" in system and "casual" in system and "feminine" in system
    assert "Luis Vega: ¿vienes a la banda?" in user and user.rstrip().endswith("yes! what time? I need to repair first")
    assert "format" not in post.calls[0][1]


def test_outgoing_other_language_and_neutral():
    post = FakePost(text_reply("bora!"))
    OllamaClient(post=post).translate_outgoing("let's go!", "pt", [], reply_as=None)
    system = post.calls[0][1]["messages"][0]["content"]
    assert "Brazilian Portuguese" in system and "feminine" not in system


def test_outgoing_cleanup_and_offline():
    post = FakePost(text_reply('Spanish: "listo, voy"'))
    assert OllamaClient(post=post).translate_outgoing("ready, coming", "es", []) == "listo, voy"
    assert OllamaClient(post=FakePost(exc=URLError("x"))).translate_outgoing("ready", "es", []) is None
