from guildlingo.glossary import Glossary


def test_default_hints():
    g = Glossary.load(None)
    h = g.hints("nmms wey ya llegue alv", "es")
    assert any(x.startswith("nmms =") for x in h) and any(x.startswith("alv =") for x in h)


def test_hint_needs_whole_word():
    g = Glossary.load(None)
    assert not any(x.startswith("x =") for x in g.hints("xander dice hola", "es"))


def test_user_file_overrides(tmp_path):
    p = tmp_path / "glossary.json"
    p.write_text('{"keep_names": ["Chuy"], "es": {"wey": "buddy"}}', encoding="utf-8")
    g = Glossary.load(p)
    assert "wey = buddy" in g.hints("ya wey", "es") and "Chuy" in g.keep_names


def test_inline_glosses():
    g = Glossary.load(None)
    assert g.substitute("nmms wey ya llegue alv", "es") == "no way! dude ya llegue lol"
    assert g.substitute("jaja eres bien manca wey", "es") == "jaja eres bien bad at the game dude"
    assert g.substitute("vendo ⟦1⟧ barato", "es") == "vendo ⟦1⟧ barato"


def test_leftover_slang():
    g = Glossary.load(None)
    assert g.leftover("nmms wey I'm here alv", "nmms wey ya llegue alv", "es") == {"nmms", "wey", "alv"}
    assert g.leftover("No way dude, I'm here lol", "nmms wey ya llegue alv", "es") == set()
