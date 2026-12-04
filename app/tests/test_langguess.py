from guildlingo.langguess import guess, LAUGH_ONLY


def test_spanish_slang(): assert guess("nmms wey ya llegue alv") == "es"
def test_spanish_plain(): assert guess("espérenme tantito, ahorita vengo") == "es"
def test_spanish_question(): assert guess("oye ana, ¿vienes a MC hoy en la noche?") == "es"
def test_portuguese(): assert guess("vlw mano, bora fazer a dungeon depois") == "pt"
def test_german(): assert guess("kann jemand mir bitte helfen, ich bin neu hier") == "de"
def test_french(): assert guess("quelqu'un pour faire le donjon avec moi stp") == "fr"
def test_russian(): assert guess("кто идет в рейд сегодня") == "ru"
def test_korean(): assert guess("오늘 레이드 가실 분") == "ko"
def test_english(): assert guess("LF enchanter with Enchant 2H Weapon - Lesser Strength") == "en"
def test_english_with_link_text(): assert guess("Enchanter LFW [Enchanting: Enchant Bracer]") == "en"
def test_english_guild_ad():
    assert guess("is bringing back raiders, new and vetted for PvE and PvP! Message for more info!") == "en"


def test_short_lines_skipped():
    for s in ["gg", "ty", "lol", "inv", "Ana Torres", "ok", "+1", "wtb darn port"]:
        assert guess(s) in (None, "en"), s


def test_laugh_only():
    assert LAUGH_ONLY.fullmatch("jajajaja xD")
    assert LAUGH_ONLY.fullmatch("kkkkkk")
    assert not LAUGH_ONLY.fullmatch("jaja que paso")


def test_item_line_with_link():
    assert guess("vendo esto barato, mp|cnIQ1:|Hitem:4234::::::::60:1488:::::::::|h[Heavy Leather]|h|r") == "es"


SPANISH_GUILD_LINES = [
    "Trae al boss, no hagas pull todavía",
    "esperen tantito, ya voy",
    "quién tiene invite para la banda?",
    "alguien me ayuda con una quest",
    "vamos a darle, ya estamos todos",
    "listo para el pull",
    "no tengo pociones, alguien me vende?",
    "me voy a dormir, buenas noches",
    "el tanque se murió otra vez",
    "cuánto cuesta el encantamiento?",
    "dónde está el healer",
    "hagan focus al de la izquierda",
    "jalo, nomás me conecto con mi main",
    "ya casi llego, estoy volando",
]
ENGLISH_LINES = [
    "Not being able to spell Dungeon is a red flag",
    "maybe dunegons are better than dungeons",
    "Wts 55 Water/Ports! PST!",
    "LFW [Enchanting] Bracers STR +5 / STAM +5 // Boots AGI + 4 FREE at SW Fountain! YES FREE!!! Tips appreciated!",
    "wtb darn port",
    "no I don't think so",
    "Blessing of Wisdom Pleaase",
    "Why I cant reset my legacy talents? I unlearned I asked the talent class points on both spc and still dont work",
]


def test_spanish_guild_lines():
    missed = [s for s in SPANISH_GUILD_LINES if guess(s) != "es"]
    assert missed == []


def test_english_lines_stay_english():
    wrong = [s for s in ENGLISH_LINES if guess(s) not in ("en", None)]
    assert wrong == []
