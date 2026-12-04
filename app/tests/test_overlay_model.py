from guildlingo.messages import ChatFrame, ChatMessage
from guildlingo.overlay_model import OverlayModel
from guildlingo.translator import Result


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def res(text="hola amigos", channel="GUILD", sender="Ana Torres", english="hi friends"):
    return Result(ChatMessage(channel, sender, text), "es", english, None, "model")


def model(**kw):
    c = Clock()
    return OverlayModel(seconds=kw.get("seconds", 30), popup_seconds=kw.get("popup", 8),
                        max_lines=kw.get("max_lines", 6), clock=c), c


def test_default_layout_without_frame():
    m, _ = model()
    assert m.geometry() is None
    m.add(res())
    assert len(m.visible_lines()) == 1


def test_layout_above_chat_frame():
    m, _ = model()
    m.set_frame(ChatFrame(38, 878, 806, 225, True))
    assert m.geometry() == (38, 874, 806)


def test_lines_expire():
    m, c = model(seconds=30)
    m.add(res())
    c.t += 29
    assert len(m.visible_lines()) == 1
    c.t += 2
    assert m.visible_lines() == []


def test_hidden_chat_shows_only_fresh_lines():
    m, c = model(popup=8)
    m.set_frame(ChatFrame(38, 878, 806, 225, False))
    m.add(res(english="old"))
    c.t += 5
    m.add(res(english="new"))
    assert [l.english for l in m.visible_lines()] == ["old", "new"]
    c.t += 4
    assert [l.english for l in m.visible_lines()] == ["new"]
    c.t += 5
    assert m.visible_lines() == []
    m.set_frame(ChatFrame(38, 878, 806, 225, True))      # chat shown again: recent lines come back
    assert [l.english for l in m.visible_lines()] == ["old", "new"]


def test_caps_lines():
    m, _ = model(max_lines=6)
    for i in range(20):
        m.add(res(english=f"line {i}"))
    assert [l.english for l in m.visible_lines()] == [f"line {i}" for i in range(14, 20)]


def test_toggle_shows_original():
    m, _ = model()
    m.add(res(text="nmms wey ya llegue alv", english="No way dude, I'm here lol"), notes=["nmms = no way"])
    line = m.visible_lines()[0]
    assert not line.expanded
    m.toggle(line.id)
    line = m.visible_lines()[0]
    assert line.expanded and line.original == "nmms wey ya llegue alv" and line.notes == ["nmms = no way"]


def test_channel_letters_and_colors():
    m, _ = model(max_lines=20)
    for ch in ["GUILD", "OFFICER", "PARTY", "RAID", "RAID_WARNING", "INSTANCE", "WHISPER", "SAY", "YELL", "CHANNEL:Trade - City"]:
        m.add(res(channel=ch))
    got = [(l.letter, l.color) for l in m.visible_lines()]
    assert got == [("G", "#40FF40"), ("O", "#40C040"), ("P", "#AAAAFF"), ("R", "#FF7F00"), ("R", "#FF4800"),
                   ("I", "#FF7F00"), ("W", "#FF80FF"), ("S", "#FFFFFF"), ("Y", "#FF4040"), ("C", "#FFC0C0")]


def test_links_shown_as_names():
    m, _ = model()
    m.add(res(english="Selling |cnIQ1:|Hitem:4234::::::::60:1488:::::::::|h[Heavy Leather]|h|r cheap"))
    assert m.visible_lines()[0].english == "Selling [Heavy Leather] cheap"


def test_reply_panel_shows_and_expires():
    from guildlingo.replies import ReplyResult
    m, c = model()
    assert m.reply_panel() is None
    m.set_reply(ReplyResult("GUILD", "es", ["¡sí! ¿a qué hora?", "parte dos"], "yes! what time?"))
    panel = m.reply_panel()
    assert panel == ["→ Guild: ¡sí! ¿a qué hora?", "Says back: yes! what time?", "Ctrl+V ready (part 1/2)"]
    c.t += 31
    assert m.reply_panel() is None
    m.set_reply(ReplyResult("GUILD", "es", error="no translation: is Ollama running?"))
    assert m.reply_panel() == ["→ Guild: no translation: is Ollama running?"]
