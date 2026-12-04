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


def test_skull_icon_case_insensitive():
    clean, pieces = protect("pull {Skull} first")
    assert clean == "pull ⟦1⟧ first" and pieces == ["{Skull}"]
