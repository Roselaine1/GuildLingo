from guildlingo.live import LiveApp
from guildlingo.messages import ChatMessage, Identity
from guildlingo.translator import Result


class FakeLoop:
    def __init__(self, batches, statuses=None):
        self.batches, self.statuses = list(batches), list(statuses or [])
        self.status, self.dropped, self.cell_px, self.gamma = "waiting for WoW", 0, None, 1.0

    def step(self):
        if self.statuses:
            self.status = self.statuses.pop(0)
        return self.batches.pop(0) if self.batches else []


class FakeTranslator:
    def __init__(self):
        self.own = None

    def set_own_name(self, n):
        self.own = n

    def handle(self, msg):
        if "nmms" in msg.text:
            return Result(msg, "es", "No way dude, I finally made it lol", "joking", "model")
        return None

    def close(self):
        pass


class FakeClient:
    def __init__(self):
        self.warmed = self.unloaded = 0
        self.down_since = None

    def warm(self):
        self.warmed += 1

    def unload(self):
        self.unloaded += 1


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def app(batches, statuses=None, client=None, clock=None):
    out = []
    a = LiveApp(FakeLoop(batches, statuses), FakeTranslator(), client or FakeClient(), out=out.append,
                clock=clock or Clock(), threaded=False)
    return a, out


def test_identity_sets_own_name():
    a, _ = app([[Identity("Ana Torres")]])
    a.step()
    assert a.translator.own == "Ana Torres"


def test_prints_translation_under_line():
    a, out = app([[ChatMessage("GUILD", "Chuyito Ramos", "nmms wey ya llegue alv"),
                   ChatMessage("CHANNEL:Trade", "X Y", "LF tank")]])
    a.step()
    lines = [l for l in out if not l.startswith("--")]
    assert lines[0].endswith("[GUILD] Chuyito Ramos: nmms wey ya llegue alv")
    assert lines[1] == "             → No way dude, I finally made it lol (es, joking)"
    assert lines[2].endswith("[CHANNEL:Trade] X Y: LF tank") and len(lines) == 3


def test_warm_on_wow_found_and_unload_after_60s():
    clock, client = Clock(), FakeClient()
    statuses = ["waiting for WoW", "live", "live", "waiting for WoW", "waiting for WoW", "waiting for WoW"]
    a, _ = app([[]] * 6, statuses, client, clock)
    a.step()
    assert client.warmed == 0
    a.step(); a.step()
    assert client.warmed == 1
    a.step(); clock.t += 30; a.step()
    assert client.unloaded == 0
    clock.t += 31; a.step()
    assert client.unloaded == 1


def test_offline_warning_once():
    client = FakeClient()
    a, out = app([[]] * 4, client=client)
    client.down_since = 1.0
    a.step(); a.step()
    assert sum("translator offline" in l for l in out) == 1
    client.down_since = None
    a.step()
    client.down_since = 2.0
    a.step()
    assert sum("translator offline" in l for l in out) == 2


def test_threaded_mode_prints_result_later():
    import time
    out = []
    a = LiveApp(FakeLoop([[ChatMessage("GUILD", "C R", "nmms wey ya llegue alv")], [], [], []]), FakeTranslator(),
                FakeClient(), out=out.append, clock=Clock(), threaded=True)
    for _ in range(4):
        a.step(); time.sleep(0.05)
    assert any(l.strip().startswith("→ No way dude") for l in out)


def test_warm_does_not_block_the_loop():
    import time
    class SlowClient(FakeClient):
        def warm(self):
            time.sleep(0.5); super().warm()
    client = SlowClient()
    a = LiveApp(FakeLoop([[]] * 3, ["live", "live", "live"]), FakeTranslator(), client, out=[].append,
                clock=Clock(), threaded=True)
    t = time.monotonic(); a.step(); assert time.monotonic() - t < 0.2
    time.sleep(0.7); assert client.warmed == 1


def test_callbacks_get_results_and_frames():
    from guildlingo.messages import ChatFrame
    results, frames = [], []
    a = LiveApp(FakeLoop([[ChatFrame(1, 2, 3, 4, True), ChatMessage("GUILD", "C R", "nmms wey ya llegue alv")]]),
                FakeTranslator(), FakeClient(), out=[].append, clock=Clock(), threaded=False,
                on_result=results.append, on_frame=frames.append)
    a.step()
    assert frames == [ChatFrame(1, 2, 3, 4, True)] and results[0].english.startswith("No way dude")


class FakeReplier:
    def __init__(self):
        self.requests, self.own = [], []

    def handle_request(self, req):
        from guildlingo.replies import ReplyResult
        self.requests.append(req)
        return ReplyResult(req.target, "es", ["¡sí! ¿a qué hora?"], "yes! what time?")

    def on_own_line(self, msg):
        self.own.append(msg)
        return None


class OwnAwareTranslator(FakeTranslator):
    def is_own(self, msg):
        return msg.sender == "Ana Torres" or msg.channel == "WHISPER_INFORM"


def test_reply_request_goes_to_replier_and_is_shown():
    from guildlingo.messages import ReplyRequest
    out, replies = [], []
    rep = FakeReplier()
    a = LiveApp(FakeLoop([[ReplyRequest("GUILD", "yes! what time?")]]), OwnAwareTranslator(), FakeClient(),
                out=out.append, clock=Clock(), threaded=False, replier=rep, on_reply=replies.append)
    a.step()
    assert rep.requests and replies[0].parts == ["¡sí! ¿a qué hora?"]
    assert any("¡sí! ¿a qué hora?" in l and "Ctrl+V" in l for l in out) and any("says back" in l for l in out)


def test_own_lines_go_to_replier():
    rep = FakeReplier()
    a = LiveApp(FakeLoop([[ChatMessage("GUILD", "Ana Torres", "¡sí! ¿a qué hora?")]]), OwnAwareTranslator(),
                FakeClient(), out=[].append, clock=Clock(), threaded=False, replier=rep)
    a.step()
    assert rep.own and rep.own[0].text == "¡sí! ¿a qué hora?"
